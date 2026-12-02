"""Marketing attribution must never credit demonstration accounts or ambiguous campaigns."""
import uuid
from app.services.marketing.attributed_performance import single_touch_credit


def test_direct_single_touch_attribution():
    quote, campaign = uuid.uuid4(), uuid.uuid4()
    credit, ambiguous = single_touch_credit([(quote, campaign), (quote, campaign)])
    assert credit == {quote: campaign}
    assert not ambiguous


def test_multiple_campaign_touches_do_not_claim_exclusive_conversion():
    quote, first, second = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    credit, ambiguous = single_touch_credit([(quote, first), (quote, second)])
    assert quote not in credit
    assert quote in ambiguous


def test_empty_or_unlinked_events_do_not_claim_conversions():
    campaign = uuid.uuid4()
    assert single_touch_credit([(None, campaign), (None, None)]) == ({}, set())
