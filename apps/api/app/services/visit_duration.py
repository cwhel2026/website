"""Size-aware visit estimates from frozen quotation labour, not today's price rules."""
import json
import math
from decimal import Decimal
from sqlalchemy import select
from app.models.quotation import Quotation, QuotationCalculation


def allocate_visit_minutes(labour_hours, crew_size, prep_default, coat_default):
    crew = max(1, int(crew_size or 1))
    total = max(prep_default + coat_default, math.ceil(float(Decimal(str(labour_hours or 0))) * 60 / crew))
    share = prep_default / max(1, prep_default + coat_default)
    prep = max(prep_default, math.ceil(total * share / 15) * 15)
    coat = max(coat_default, math.ceil(total * (1-share) / 15) * 15)
    return prep, coat


async def visit_durations(db, job, settings):
    prep, coat = settings.default_prep_duration_minutes, settings.default_coat_duration_minutes
    if not job or not job.quotation_id:
        return prep, coat
    quote = await db.get(Quotation, job.quotation_id)
    if not quote:
        return prep, coat
    calc = await db.scalar(select(QuotationCalculation).where(QuotationCalculation.quotation_id == quote.id)
        .order_by(QuotationCalculation.version.desc()).limit(1))
    costs = json.loads(calc.breakdown_json).get('costs', {}) if calc else {}
    return allocate_visit_minutes(quote.estimated_labour_hours, costs.get('crew_size', 1), prep, coat)
