"""Statutory compliance calendar — deadlines from company facts, not assumptions."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import CompanyProfile, PayrollStatus, VatStatus
from app.models.compliance import ComplianceObligation, ComplianceStatus


def add_months(value: date, months: int) -> date:
    year, month = divmod(value.year * 12 + value.month - 1 + months, 12)
    month += 1
    return date(year, month, min(value.day, monthrange(year, month)[1]))


async def refresh_compliance_calendar(db: AsyncSession) -> list[ComplianceObligation]:
    profile = await db.execute(select(CompanyProfile).limit(1))
    prof = profile.scalar_one_or_none()

    templates: list[dict] = [
        {
            "slug": "confirmation_statement",
            "title": "Confirmation statement (Companies House)",
            "plain_language": (
                "Confirm your company details with Companies House at least once every 12 months."
            ),
            "why_it_matters": "Late filing can lead to penalties and strike-off risk.",
            "source_url": "https://www.gov.uk/government/organisations/companies-house",
            "sort_order": 10,
        },
        {
            "slug": "annual_accounts",
            "title": "Annual accounts filing",
            "plain_language": "File statutory accounts with Companies House after each financial year.",
            "why_it_matters": "Overdue accounts are published as overdue on the public register.",
            "source_url": "https://www.gov.uk/annual-accounts",
            "sort_order": 20,
        },
        {
            "slug": "corporation_tax_return",
            "title": "Corporation tax return (CT600)",
            "plain_language": (
                "File CT600 within 12 months of the corporation tax accounting period end. Payment has a separate deadline."
            ),
            "why_it_matters": "Penalties accrue for late returns and late payment.",
            "source_url": "https://www.gov.uk/corporation-tax",
            "sort_order": 30,
        },
        {
            "slug": "corporation_tax_payment",
            "title": "Corporation tax payment",
            "plain_language": "Confirm the HMRC accounting period and liability; payment is normally due nine months and one day after period end.",
            "why_it_matters": "Late payment can attract interest.",
            "source_url": "https://www.gov.uk/pay-corporation-tax",
            "sort_order": 31,
        },
        {
            "slug": "corporation_tax_registration",
            "title": "Corporation tax registration",
            "plain_language": "Notify HMRC within three months of starting business activity; confirm registration in your business tax account.",
            "why_it_matters": "HMRC needs accurate trading dates.",
            "source_url": "https://www.gov.uk/limited-company-formation/company-records",
            "sort_order": 5,
        },
        {
            "slug": "personal_sa",
            "title": "Director Self Assessment",
            "plain_language": (
                "If HMRC requires a personal tax return (salary, dividends, other income), file and pay by 31 January."
            ),
            "why_it_matters": "Missed Self Assessment deadlines carry automatic penalties.",
            "source_url": "https://www.gov.uk/self-assessment-tax-returns",
            "sort_order": 40,
        },
    ]

    if prof and prof.vat_status == VatStatus.REGISTERED:
        templates.append(
            {
                "slug": "vat_return",
                "title": "VAT return and payment",
                "plain_language": "Submit your VAT return and pay VAT due for each VAT period.",
                "why_it_matters": "Late VAT attracts surcharges and interest.",
                "source_url": "https://www.gov.uk/how-to-pay-vat",
                "sort_order": 50,
            }
        )

    if prof and prof.paye_status == PayrollStatus.REGISTERED:
        templates.append(
            {
                "slug": "paye_rti",
                "title": "PAYE / RTI payroll submissions",
                "plain_language": "Report payroll to HMRC on or before each payday through RTI.",
                "why_it_matters": "Late RTI can stop EPS submissions and trigger penalties.",
                "source_url": "https://www.gov.uk/running-payroll",
                "sort_order": 60,
            }
        )

    existing = await db.execute(select(ComplianceObligation))
    by_slug = {o.slug: o for o in existing.scalars().all()}
    today = date.today()
    out: list[ComplianceObligation] = []

    for spec in templates:
        ob = by_slug.get(spec["slug"])
        if ob is None:
            ob = ComplianceObligation(
                slug=spec["slug"],
                title=spec["title"],
                plain_language=spec["plain_language"],
                why_it_matters=spec["why_it_matters"],
                source_url=spec["source_url"],
                sort_order=spec["sort_order"],
                status=ComplianceStatus.INFO_REQUIRED,
            )
            db.add(ob)
        else:
            ob.title = spec["title"]
            ob.plain_language = spec["plain_language"]
            ob.why_it_matters = spec["why_it_matters"]
            ob.source_url = spec["source_url"]

        # Recurring deadlines cannot be inferred from incorporation alone:
        # obtain the current Companies House and HMRC periods first.
        if ob.evidence_note and ob.status in (
            ComplianceStatus.COMPLETED, ComplianceStatus.ACCEPTED,
            ComplianceStatus.SUBMITTED,
        ):
            out.append(ob)
            continue
        due: date | None = None
        if prof and spec["slug"] == "corporation_tax_registration":
            if prof.corporation_tax_registered is True:
                ob.status = ComplianceStatus.COMPLETED
                ob.due_date = None
                out.append(ob)
                continue
            if prof.trading_start_date:
                due = add_months(prof.trading_start_date, 3)
        ob.rule_version = "verified-period-required-v2"
        ob.due_date = due
        if due is None:
            ob.status = ComplianceStatus.INFO_REQUIRED
        elif due < today:
            ob.status = ComplianceStatus.OVERDUE
        elif (due - today).days <= 30:
            ob.status = ComplianceStatus.PREPARATION_REQUIRED
        else:
            ob.status = ComplianceStatus.UPCOMING
        out.append(ob)

    await db.flush()
    return out


async def upcoming_reminders(db: AsyncSession, within_days: int = 90) -> list[dict]:
    obligations = await refresh_compliance_calendar(db)
    today = date.today()
    horizon = today + timedelta(days=within_days)
    rows: list[dict] = []
    for ob in sorted(obligations, key=lambda x: (x.due_date or date.max, x.sort_order)):
        if ob.due_date and ob.due_date <= horizon:
            days_left = (ob.due_date - today).days
            rows.append(
                {
                    "slug": ob.slug,
                    "title": ob.title,
                    "due_date": ob.due_date.isoformat(),
                    "days_left": days_left,
                    "status": ob.status.value,
                    "plain_language": ob.plain_language,
                    "why_it_matters": ob.why_it_matters,
                    "source_url": ob.source_url,
                }
            )
    return rows