from app.services.ai.company_memory import parse_decision


def test_decision_requires_reason():
    assert parse_decision("/decision pricing = Remove minimum | Improve small job conversion") == ("pricing", "Remove minimum", "Improve small job conversion")
    assert parse_decision("/decision pricing = Remove minimum") is None
    assert parse_decision("/decision pricing = Remove minimum |   ") is None
    assert parse_decision("/decision BAD = Change | Reason") is None
