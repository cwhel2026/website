from dataclasses import dataclass
import json
import os
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.pricing import PricingProfile, PricingRule, PricingRuleType
from app.models.quotation import SurfaceCondition
from app.models.service import Service, ServiceCategory, SurfaceType
from app.models.territory import Territory
from app.services.restoration_materials import MaterialSpec, estimate_materials
from app.models.restoration_product import RestorationProduct
from app.models.restoration_labour import RestorationLabourProfile
from app.services.volume_discounts import DEFAULT_RATES, SERVICES, volume_discount
from app.models.volume_discount_policy import VolumeDiscountPolicy


PROGRESSIVE_RATES = {
    "tarmac-driveway-restoration": ("12.50", "11", "10", "9", "8", "7", "6.50"),
    "block-paving-cleaning-sealing": ("14", "12.50", "11.50", "10.50", "9.50", "8.50", "8"),
}


def progressive_works(area: Decimal, slug: str) -> Decimal:
    remaining = area
    total = Decimal("0")
    for width, rate in zip((25, 25, 50, 100, 150, 150, None), PROGRESSIVE_RATES[slug], strict=True):
        units = remaining if width is None else min(remaining, Decimal(width))
        total += units * Decimal(rate)
        remaining -= units
        if remaining <= 0:
            break
    return money(total)


EXTRA_DISCOUNTS = ((50, 5), (100, 10), (200, 15), (350, 20), (500, 25), (1000, 30))


def hybrid_works(area: Decimal, slug: str) -> Decimal:
    """Apply whole-job discounts with a monotonic floor at each threshold."""
    rate = Decimal("0")
    floor = Decimal("0")
    for threshold, percent in EXTRA_DISCOUNTS:
        if area < threshold:
            break
        floor = max(floor, progressive_works(Decimal(threshold), slug) * (1 - rate / 100))
        rate = Decimal(percent)
    return money(max(floor, progressive_works(area, slug) * (1 - rate / 100)))


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def round_up_to_nearest_five(value: Decimal) -> Decimal:
    """Customer-facing total: round the VAT-inclusive figure up to the next £5."""
    step = Decimal("5")
    units = (value / step).to_integral_value(rounding=ROUND_CEILING)
    return units * step


# Specified travel rates used only when the active profile has no TRAVEL rule.
SPEC_TRAVEL_GBP_PER_MILE = Decimal("0.45")
SPEC_DRIVING_GBP_PER_HOUR = Decimal("25")
# Same planning speed the scheduler uses for drive-time estimates.
ASSUMED_SPEED_KMH = Decimal("45")
KM_PER_MILE = Decimal("1.609344")


def fuel_assumptions() -> tuple[Decimal, Decimal, str]:
    """UK imperial MPG and GBP/litre; defaults are estimates, not receipts."""
    try:
        mpg = Decimal(os.getenv("SURFACECOAT_VAN_MPG", "30"))
        price = Decimal(os.getenv("SURFACECOAT_DIESEL_GBP_PER_LITRE", "1.80"))
        if not mpg.is_finite() or not price.is_finite() or not 5 <= mpg <= 100 or not 0 < price <= 5:
            raise ValueError("Invalid fuel settings")
        source = "configured" if os.getenv("SURFACECOAT_VAN_MPG") and os.getenv("SURFACECOAT_DIESEL_GBP_PER_LITRE") else "planning_defaults"
        return mpg, price, source
    except (ArithmeticError, ValueError):
        return Decimal("30"), Decimal("1.80"), "invalid_settings_fallback"


def estimated_fuel_cost(miles: Decimal, mpg: Decimal, price: Decimal) -> Decimal:
    return money(miles / mpg * Decimal("4.54609") * price)


def visit_count(*, requires_washing: bool, customer_washed_already: bool, requires_coating: bool) -> int:
    """Washing and coating are separate visits, each with its own return journey."""
    washing_visit = requires_washing and not customer_washed_already
    if washing_visit and requires_coating:
        return 2
    return 1


@dataclass
class QuotationSectionInput:
    label: str
    length_m: Decimal | None
    width_m: Decimal | None
    area_sqm: Decimal


@dataclass
class PricingInput:
    service: Service
    surface_type: SurfaceType
    surface_condition: SurfaceCondition
    sections: list[QuotationSectionInput]
    requires_washing: bool
    customer_washed_already: bool
    territory: Territory | None
    distance_km_from_base: Decimal
    # "launch" (£10/m² tarmac) or "standard" (£12/m²). Other surfaces need their own rules.
    pricing_tier: str = "launch"
    charge_vat: bool = False
    vat_rate: Decimal = Decimal("0")
    driving_hours_one_way: Decimal | None = None
    material_specs: list[MaterialSpec] | None = None
    travel_estimated: bool = False


@dataclass
class PricingResult:
    subtotal_ex_vat_gbp: Decimal
    vat_gbp: Decimal
    total_inc_vat_gbp: Decimal
    estimated_labour_hours: Decimal
    estimated_materials_gbp: Decimal
    estimated_travel_gbp: Decimal
    estimated_contribution_gbp: Decimal
    meets_minimum_margin: bool
    requires_approval: bool
    vat_charged: bool
    vat_rate_percent: Decimal
    breakdown: dict
    pricing_profile_id: UUID
    total_area_sqm: Decimal


CONDITION_MULTIPLIER = {
    SurfaceCondition.GOOD: Decimal("1.00"),
    SurfaceCondition.FAIR: Decimal("1.05"),
    SurfaceCondition.POOR: Decimal("1.15"),
    SurfaceCondition.HEAVILY_DEGRADED: Decimal("1.30"),
}

LABOUR_HOURS_PER_SQM = {
    ServiceCategory.RESTORATION: Decimal("0.035"),
    ServiceCategory.CLEANING: Decimal("0.022"),
    ServiceCategory.REPAIR: Decimal("0.055"),
    ServiceCategory.COMMERCIAL: Decimal("0.028"),
}

MATERIAL_COST_PER_SQM = {
    ServiceCategory.RESTORATION: Decimal("3.20"),
    ServiceCategory.CLEANING: Decimal("0.65"),
    ServiceCategory.REPAIR: Decimal("4.50"),
    ServiceCategory.COMMERCIAL: Decimal("2.80"),
}

DEFAULT_LABOUR_RATE = Decimal("42.00")


async def get_active_pricing_profile(db: AsyncSession) -> PricingProfile:
    result = await db.execute(
        select(PricingProfile)
        .options(selectinload(PricingProfile.rules))
        .where(PricingProfile.is_active.is_(True))
        .order_by(PricingProfile.version.desc())
        .limit(1)
    )
    profile = result.scalar_one_or_none()
    if profile is None:
        raise ValueError("No active pricing profile configured")
    return profile


def _is_active(rule: PricingRule) -> bool:
    return rule.is_active is not False


def _rule_amount(rules: list[PricingRule], rule_type: PricingRuleType) -> Decimal | None:
    for rule in rules:
        if rule.rule_type == rule_type and _is_active(rule):
            return rule.amount_gbp
    return None


def _travel_rates(rules: list[PricingRule]) -> tuple[Decimal, Decimal]:
    for rule in rules:
        if rule.rule_type == PricingRuleType.TRAVEL and _is_active(rule):
            per_mile = rule.amount_gbp if rule.amount_gbp > 0 else SPEC_TRAVEL_GBP_PER_MILE
            hourly = (
                rule.percentage
                if rule.percentage is not None and rule.percentage > 0
                else SPEC_DRIVING_GBP_PER_HOUR
            )
            return per_mile, hourly
    return SPEC_TRAVEL_GBP_PER_MILE, SPEC_DRIVING_GBP_PER_HOUR


async def calculate_quotation(
    db: AsyncSession, data: PricingInput
) -> PricingResult:
    profile = await get_active_pricing_profile(db)
    rules = list(profile.rules)
    if not rules:
        result = await db.execute(
            select(PricingRule).where(PricingRule.profile_id == profile.id)
        )
        rules = list(result.scalars().all())

    total_area = sum((s.area_sqm for s in data.sections), Decimal("0"))
    if total_area <= 0:
        raise ValueError("Total area must be greater than zero")

    tier = data.pricing_tier if data.pricing_tier in ("launch", "standard") else "launch"
    approved = profile.name == "surfacecoat-approved-restoration" and data.service.category == ServiceCategory.RESTORATION
    approved_rule = None
    if approved:
        label = "approved"
        if data.surface_type == SurfaceType.IMPRINTED_CONCRETE:
            label = "approved-colour" if data.service.slug == "imprinted-concrete-colour-restoration" else "approved-clear"
        approved_rule = next((r for r in rules if r.rule_type == PricingRuleType.PER_SQM and _is_active(r) and r.surface_type == data.surface_type and r.label == label), None)
        tier = label
    base_rate = approved_rule.amount_gbp if approved_rule is not None else _rule_for_surface(rules, data.surface_type, data.service.category, tier)
    if base_rate is None or base_rate <= 0:
        raise ValueError(
            f"Pricing for {data.surface_type.value} ({tier}) is not configured. "
            "Add an active per-m² rule before quoting this surface."
        )
    # Published £/m² rates are not inflated by condition. Condition stays on the quote record.
    condition_mult = Decimal("1.00")
    commercial_mult = Decimal("1.00")
    if data.service.is_commercial:
        configured = _rule_amount(rules, PricingRuleType.COMMERCIAL_MULTIPLIER)
        commercial_mult = configured if configured is not None and configured >= 1 else Decimal("1")

    surface_subtotal = money(total_area * base_rate * condition_mult * commercial_mult)

    progressive = approved and data.service.slug in PROGRESSIVE_RATES
    if progressive:
        base_rate = Decimal(PROGRESSIVE_RATES[data.service.slug][0])
        surface_subtotal = money(hybrid_works(total_area, data.service.slug) * commercial_mult)
        tier = "hybrid-v2"

    washing_charge = Decimal("0")
    if not approved and data.requires_washing and not data.customer_washed_already:
        wash_rate = _rule_amount(rules, PricingRuleType.WASHING_SURCHARGE)
        if wash_rate is not None and wash_rate > 0:
            washing_charge = money(total_area * wash_rate)

    coating_charge = Decimal("0")
    if not approved and data.service.requires_coating:
        coat_rate = _rule_amount(rules, PricingRuleType.COATING_SURCHARGE)
        if coat_rate is not None and coat_rate > 0:
            coating_charge = money(total_area * coat_rate)

    minimum_job = _rule_amount(rules, PricingRuleType.MINIMUM_JOB)
    if minimum_job is None and not approved:
        raise ValueError("No minimum job charge configured on the active pricing profile")
    territory_minimum = (
        data.territory.minimum_job_value_gbp if data.territory else Decimal("0")
    )
    effective_minimum = Decimal("0") if approved else max(minimum_job, territory_minimum)

    # Minimum applies to the works (surface + washing + coating) before travel.
    # Travel is added afterwards. This order is intentional and matches the previous engine.
    works_before_minimum = surface_subtotal + washing_charge + coating_charge
    minimum_adjustment = money(max(Decimal("0"), effective_minimum - works_before_minimum))
    subtotal_before_travel = works_before_minimum + minimum_adjustment

    visits = visit_count(
        requires_washing=data.requires_washing,
        customer_washed_already=data.customer_washed_already,
        requires_coating=bool(data.service.requires_coating),
    )
    if approved:
        visits = 2
        if data.driving_hours_one_way is None:
            raise ValueError("Road routing duration not configured")
    per_mile, per_hour = _travel_rates(rules)
    miles_one_way = data.distance_km_from_base / KM_PER_MILE
    hours_one_way = (
        data.distance_km_from_base / ASSUMED_SPEED_KMH
        if data.distance_km_from_base > 0
        else Decimal("0")
    )
    if data.driving_hours_one_way is not None:
        hours_one_way = data.driving_hours_one_way
    legs = Decimal(visits * 2)
    mileage_charge = money(miles_one_way * per_mile * legs)
    driving_charge = money(hours_one_way * per_hour * legs)
    travel = money(mileage_charge + driving_charge)

    net_before_round = money(subtotal_before_travel + travel)
    # Round the amount the customer pays, after VAT when it applies.
    # Do not fold a VAT-inclusive uplift back into the net lines: that made
    # £600 + £74.80 + £0.24 fail to equal either £675 or £810.
    if data.charge_vat and data.vat_rate > 0:
        vat_gbp = money(net_before_round * data.vat_rate)
        exact_payable = money(net_before_round + vat_gbp)
        total_payable = round_up_to_nearest_five(exact_payable)
        rounding_uplift = money(total_payable - exact_payable)
        subtotal_ex_vat = net_before_round
        vat_charged = True
        vat_rate_percent = (data.vat_rate * Decimal("100")).quantize(Decimal("0.01"))
    else:
        total_payable = round_up_to_nearest_five(net_before_round)
        rounding_uplift = money(total_payable - net_before_round)
        subtotal_ex_vat = total_payable
        vat_gbp = Decimal("0.00")
        vat_charged = False
        vat_rate_percent = Decimal("0.00")
    total_inc_vat = total_payable

    labour_rate = DEFAULT_LABOUR_RATE
    hours_per_sqm = LABOUR_HOURS_PER_SQM.get(
        data.service.category, Decimal("0.03")
    )
    fixed_hours = Decimal("0.75")
    crew_size = 1
    labour_basis = "Provisional service-category labour allowance"
    if approved and db is not None:
        configured_labour = await db.get(RestorationLabourProfile, data.service.slug)
        if configured_labour is not None:
            hours_per_sqm = configured_labour.hours_per_sqm
            fixed_hours = configured_labour.fixed_hours
            labour_rate = configured_labour.hourly_cost_gbp
            crew_size = configured_labour.crew_size
            labour_basis = "Configured per-service labour assumptions"
    # These are person-hours, not elapsed crew-hours. Multiply by crew
    # size to avoid silently underestimating a multi-worker job.
    labour_hours = money((total_area * hours_per_sqm + fixed_hours) * crew_size)
    labour_cost = money(labour_hours * labour_rate)

    materials_per_sqm = MATERIAL_COST_PER_SQM.get(
        data.service.category, Decimal("2.50")
    )
    if approved:
        if approved_rule is None or approved_rule.percentage is None:
            raise ValueError("Material allowance not configured")
        materials_per_sqm = approved_rule.percentage
    materials_cost = money(total_area * materials_per_sqm)
    if washing_charge > 0:
        materials_cost += money(total_area * Decimal("0.15"))
    if coating_charge > 0:
        materials_cost += money(total_area * Decimal("1.10"))

    material_plan = None
    specs = data.material_specs
    if approved and specs is None and db is not None:
        rows = (await db.execute(select(RestorationProduct).where(
            RestorationProduct.service_slug == data.service.slug
        ))).scalars().all()
        if rows:
            # Partial supplier setup must not break the public quote flow.
            # Keep the provisional allowance until *every* required component
            # is configured, then switch as one complete material plan.
            from app.services.restoration_materials import REQUIRED_COMPONENTS
            required = REQUIRED_COMPONENTS.get(data.service.slug, set())
            if {row.component for row in rows} >= required and required:
                specs = [MaterialSpec(row.component, row.unit, row.coverage_sqm_per_unit,
                                      row.pack_size, row.pack_price_gbp, row.coats,
                                      row.waste_percent) for row in rows]
    owner_default_material = False
    if approved and specs is None and data.service.slug == "tarmac-driveway-restoration":
        from app.services.restoration_materials import marlcoating_default

        specs = [marlcoating_default()]
        owner_default_material = True
    if approved and specs is not None:
        material_plan = estimate_materials(data.service.slug, total_area, specs)
        materials_cost = Decimal(material_plan['consumed_cost_gbp'])
        materials_per_sqm = money(materials_cost / total_area)

    # Customer-approved volume discount applies exactly once to the complete
    # customer price, with no separate public travel charge or altered rate.
    original_total = total_payable
    mpg, diesel_price, fuel_source = fuel_assumptions()
    total_miles = miles_one_way * legs
    fuel_cost = estimated_fuel_cost(total_miles, mpg, diesel_price)
    internal_cost_base = money(labour_cost + materials_cost + fuel_cost)
    working_days = max(1, int(
        ((labour_hours / Decimal(crew_size)) / Decimal("8")).to_integral_value(
            rounding=ROUND_CEILING
        )
    ))
    equipment_cost = Decimal("0")
    consumables_cost = Decimal("0")
    marketing_percent = Decimal("5")
    minimum_margin_percent = Decimal("50")
    max_automatic_percent = Decimal("25")
    rates = DEFAULT_RATES
    discounts_enabled = True
    configured_discount_policy = False
    # Test fakes are not real AsyncSessions, and approved pricing previously
    # supported them without needing a full SQLAlchemy transaction.
    if data.service.slug in SERVICES and isinstance(db, AsyncSession):
        policy = await db.get(VolumeDiscountPolicy, data.service.slug)
        if policy is not None:
            configured_discount_policy = True
            rates = tuple(Decimal(str(x)) for x in json.loads(policy.tiers_json))
            marketing_percent = policy.marketing_percent
            minimum_margin_percent = policy.minimum_margin_percent
            max_automatic_percent = policy.max_automatic_percent
            discounts_enabled = policy.is_enabled
            equipment_cost = money(policy.equipment_cost_per_day_gbp * working_days)
            consumables_cost = money(policy.consumables_cost_per_sqm_gbp * total_area)
    internal_cost_base = money(internal_cost_base + equipment_cost + consumables_cost)
    discount = volume_discount(
        total_area, original_total, service_slug=data.service.slug,
        costs=internal_cost_base, rates=rates, enabled=discounts_enabled and not progressive,
        marketing_percent=marketing_percent,
        minimum_margin_percent=minimum_margin_percent,
        max_automatic_percent=max_automatic_percent,
    )
    if discount["saving_gbp"] > 0:
        total_payable = discount["final_gbp"]
        total_inc_vat = total_payable
        if not vat_charged:
            subtotal_ex_vat = total_payable

    if progressive:
        # Compare with the first-band rate, keeping travel and rounding identical.
        baseline_net = money(total_area * base_rate * commercial_mult + travel)
        baseline = round_up_to_nearest_five(baseline_net + (money(baseline_net * data.vat_rate) if vat_charged else Decimal("0")))
        saving = baseline - total_payable
        discount.update(original_gbp=baseline, saving_gbp=saving,
                        applied_percent=money(saving / baseline * 100) if baseline else Decimal("0"))

    if vat_charged:
        # The invoice, deposit and GoCardless workflows require net + VAT to
        # equal the *actual customer payable total*. Rounding the gross to £5
        # changes its tax-inclusive value, so reverse-calculate VAT from the
        # frozen customer price, whether or not a discount applies.
        vat_gbp = money(total_payable * data.vat_rate / (Decimal("1") + data.vat_rate))
        subtotal_ex_vat = money(total_payable - vat_gbp)
    total_cost = money(internal_cost_base + discount["marketing_gbp"])
    revenue_ex_vat = money(total_payable - vat_gbp)
    contribution = money(revenue_ex_vat - total_cost)

    min_margin_pct = minimum_margin_percent if progressive or discount["tier_percent"] else (_rule_amount(rules, PricingRuleType.MIN_CONTRIBUTION_MARGIN) or Decimal("35"))
    if min_margin_pct > Decimal("1"):
        min_margin_pct = min_margin_pct / Decimal("100")
    margin_ratio = (
        contribution / subtotal_ex_vat if subtotal_ex_vat > 0 else Decimal("0")
    )
    meets_margin = margin_ratio >= min_margin_pct

    # Use the net-of-VAT profitability calculation, not a gross-inclusive
    # approximation, when deciding whether the 50% target needs owner review.
    requires_approval = not meets_margin or total_inc_vat >= Decimal("5000")

    breakdown = {
        "profile_id": str(profile.id),
        "profile_version": profile.version,
        "pricing_tier": tier,
        "condition_recorded": data.surface_condition.value,
        "condition_multiplier_not_applied": str(CONDITION_MULTIPLIER[data.surface_condition]),
        "rate_gbp_per_sqm": float(base_rate),
        "vat_charged": vat_charged,
        "vat_rate_percent": float(vat_rate_percent),
        "net_before_rounding_gbp": float(net_before_round),
        "customer_total_gbp": float(total_payable),
        "estimated_working_days": working_days,
        "estimated_profit_per_working_day_gbp": float(money(contribution / Decimal(working_days))),
        "volume_discount": {
            "original_gbp": float(discount["original_gbp"]),
            "percent": float(discount["applied_percent"]),
            "saving_gbp": float(discount["saving_gbp"]),
            "final_gbp": float(discount["final_gbp"]),
            "below_target_margin": bool(not meets_margin),
            "marketing_percent": float(marketing_percent),
            "policy_source": "hybrid-v2" if progressive else ("owner_configured" if configured_discount_policy else "approved_defaults"),
        },
        "minimum_rule": (
            ("Approved restoration has no minimum job charge. " if approved else "Works subtotal is raised to the greater of the pricing-rule minimum and the territory minimum. ") +
            "Travel is added after that. "
            "The amount the customer pays is then rounded up to the next £5. "
            "VAT is added before that rounding only when the company is VAT registered "
            "on the pricing date."
        ),
        "visits": visits,
        "travel_basis": "postcode_approximation" if data.travel_estimated else "road_routing",
        "travel_estimated": data.travel_estimated,
        "lines": [
            {
                "label": "Surface restoration",
                "amount_gbp": float(surface_subtotal),
                "detail": f"{total_area} sqm, progressive bands" if progressive else f"{total_area} sqm @ {base_rate} ({tier})",
            },
            {"label": "Washing", "amount_gbp": float(washing_charge)},
            {"label": "Coating", "amount_gbp": float(coating_charge)},
            {
                "label": "Minimum job adjustment",
                "amount_gbp": float(minimum_adjustment),
                "minimum_gbp": float(effective_minimum),
            },
            {
                "label": "Travel",
                "amount_gbp": float(travel),
                "mileage_gbp": float(mileage_charge),
                "driving_time_gbp": float(driving_charge),
                "return_journeys": int(legs / 2),
            },
            {"label": "Round up to £5", "amount_gbp": float(rounding_uplift)},
        ],
        "costs": {
            "labour_hours": float(labour_hours),
            "labour_gbp": float(labour_cost),
            "labour_basis": labour_basis,
            "hours_per_sqm_per_person": float(hours_per_sqm),
            "fixed_hours_per_person": float(fixed_hours),
            "hourly_cost_gbp": float(labour_rate),
            "crew_size": crew_size,
            "materials_gbp": float(materials_cost),
            "materials_per_sqm": float(materials_per_sqm),
            "materials_basis": "Owner-confirmed Marlcoating coverage (coating only)" if owner_default_material else "Configured product consumption" if material_plan is not None else ("Provisional retail cost allowance" if approved else "Legacy estimate"),
            "material_plan": material_plan,
            "contribution_gbp": float(contribution),
            "total_cost_gbp": float(total_cost),
            "marketing_gbp": float(discount["marketing_gbp"]),
            "equipment_gbp": float(equipment_cost),
            "consumables_gbp": float(consumables_cost),
            "working_days": working_days,
            "cost_inputs_provisional": True,  # fuel is an estimate, never an actual receipt
            "estimated_profit_gbp": float(contribution),
            "estimated_profit_margin_percent": float(margin_ratio * Decimal("100")),
            "travel_gbp": float(fuel_cost),  # compatibility: direct travel expense, not customer charge
            "fuel_gbp": float(fuel_cost),
            "travel_charge_gbp": float(travel),
            "travel_contribution_before_discount_gbp": float(money(travel - fuel_cost)),
            "travel_miles": float(money(total_miles)),
            "driving_hours": float(money(hours_one_way * legs)),
            "fuel_mpg_uk": float(mpg),
            "diesel_gbp_per_litre": float(diesel_price),
            "fuel_assumption_source": fuel_source,
            "travel_cost_basis": "estimated_fuel_only_v1",
            "travel_cost_exclusions": "Driving labour, vehicle wear, insurance, parking and tolls not included in fuel-only contribution.",
        },
        "margin_ratio": float(margin_ratio),
        "min_margin_required": float(min_margin_pct),
    }

    return PricingResult(
        subtotal_ex_vat_gbp=subtotal_ex_vat,
        vat_gbp=vat_gbp,
        total_inc_vat_gbp=total_inc_vat,
        estimated_labour_hours=labour_hours,
        estimated_materials_gbp=materials_cost,
        estimated_travel_gbp=travel,
        estimated_contribution_gbp=contribution,
        meets_minimum_margin=meets_margin,
        requires_approval=requires_approval,
        vat_charged=vat_charged,
        vat_rate_percent=vat_rate_percent,
        breakdown=breakdown,
        pricing_profile_id=profile.id,
        total_area_sqm=total_area,
    )


def _rule_for_surface(
    rules: list[PricingRule],
    surface: SurfaceType,
    category: ServiceCategory,
    tier: str = "launch",
) -> Decimal | None:
    candidates = [
        rule
        for rule in rules
        if rule.rule_type == PricingRuleType.PER_SQM
        and _is_active(rule)
        and rule.surface_type == surface
        and (rule.service_category is None or rule.service_category == category)
    ]
    labeled = [rule for rule in candidates if (rule.label or "") == tier]
    if labeled:
        return labeled[0].amount_gbp
    if any(rule.label for rule in candidates):
        return None
    if candidates:
        return candidates[0].amount_gbp
    return None