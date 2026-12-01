from datetime import UTC, datetime, timedelta
from app.services.finance.reserve_ledger import compare_tax_reserves

def test_reserve_gap_and_unknown():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    tax = {"data_stale": False, "corporation_tax": {"amount_gbp": 4200}}
    balances = {"pots": {"corporation_tax": {"confirmed_gbp": "3500", "confirmed_at": now.isoformat()}}}
    result = compare_tax_reserves(tax, balances, now)
    assert result["tax_pots"]["corporation_tax"]["indicative_shortfall_gbp"] == "700.00"
    assert result["tax_pots"]["paye"]["indicative_shortfall_gbp"] is None
    assert result["salary_affordability_verified"] is False
    balances["pots"]["corporation_tax"]["confirmed_at"] = (now - timedelta(days=8)).isoformat()
    assert compare_tax_reserves(tax, balances, now)["tax_pots"]["corporation_tax"]["indicative_shortfall_gbp"] is None
