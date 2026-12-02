"""Quotation replay content binding is immutable but journey token can rotate."""
from app.schemas.quotation import QuotationSubmitRequest
from app.services.quotation_persist import _submission_digest


def _request(**overrides):
    data = {
        "full_name": "Example Customer", "email": "person@example.co.uk",
        "address_line1": "1 Example Lane", "town": "Ormskirk", "postcode": "L39 2YG",
        "service_slug": "tarmac-driveway-restoration",
        "surface_type": "tarmac", "surface_condition": "fair",
        "sections": [{"length_m": 10, "width_m": 4}],
        "input_fingerprint": "a" * 64, "intention": "ready_to_book",
    }
    data.update(overrides)
    return QuotationSubmitRequest(**data)


def test_same_submission_digest_is_repeatable():
    a = _request(journey_token="a" * 43)
    b = _request(journey_token="b" * 43)
    assert _submission_digest(a, a.input_fingerprint) == _submission_digest(b, b.input_fingerprint)


def test_replay_digest_changes_with_customer_intention_and_measurement():
    source = _request()
    basis = _submission_digest(source, source.input_fingerprint)
    assert _submission_digest(_request(email="someoneelse@example.co.uk"), source.input_fingerprint) != basis
    assert _submission_digest(_request(intention="estimate_requested"), source.input_fingerprint) != basis
    assert _submission_digest(_request(sections=[{"length_m": 5, "width_m": 8}]), source.input_fingerprint) != basis
    assert _submission_digest(source, "b" * 64) != basis
