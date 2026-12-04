from app.services.marketing.territory_exploration import exploration_order


def test_unexplored_then_oldest_campaign():
    def row(code, count, last, appts=0):
        return dict(territory_code=code, recorded_paid_campaigns=count, last_campaign_created_at=last, upcoming_appointments=appts)
    rows = [row("A", 1, "2026-11-01"), row("B", 0, None), row("C", 1, "2026-01-01"), row("D", 0, None, 2)]
    assert [r["territory_code"] for r in exploration_order(rows)] == ["D", "B", "C", "A"]
