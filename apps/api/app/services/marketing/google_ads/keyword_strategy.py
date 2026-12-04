"""Planning hypotheses, never automatic keyword exclusions or bids."""
from decimal import Decimal, InvalidOperation

SEED_GROUPS = {
    "paint_alternative": ["tarmac paint", "tarmac driveway paint", "professional tarmac painting", "tarmac paint application cost"],
    "restoration": ["tarmac restoration", "restore faded tarmac", "make tarmac black again"],
    "replacement_alternative": ["alternative to replacing driveway", "restore old tarmac driveway"],
    "block_paving": ["block paving cleaning and sealing", "block paving restoration"],
}


def target_cpc(contribution, retained, click_to_enquiry, enquiry_to_completed):
    try:
        c, r, l, b = (Decimal(str(x)) for x in (contribution, retained, click_to_enquiry, enquiry_to_completed))
        if not all(x.is_finite() for x in (c, r, l, b)) or min(c, r) < 0 or not (0 <= l <= 1 and 0 <= b <= 1):
            return None
        return str((max(Decimal(0), c-r)*l*b).quantize(Decimal(".01")))
    except (InvalidOperation, ValueError, TypeError):
        return None
