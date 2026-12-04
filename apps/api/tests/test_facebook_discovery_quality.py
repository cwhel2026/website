from app.services.facebook_group_discovery import candidate_rejection

def test_wrong_leigh_locations():
    assert candidate_rejection("Greater Manchester", "Leigh", "Leigh on Sea Army Cadet Force", "Essex")
    assert candidate_rejection("Greater Manchester", "Leigh", "Leigh Creek Today", "Australia")
    assert candidate_rejection("Greater Manchester", "Leigh", "Leigh Swimmers", "Wigan")
    assert candidate_rejection("Greater Manchester", "Leigh", "Leigh Market", "") == "location_unconfirmed"

def test_local_business_group():
    assert candidate_rejection("Greater Manchester", "Leigh", "Leigh local businesses", "Wigan Greater Manchester") is None
    assert candidate_rejection("Merseyside", "Liverpool", "Liverpool local businesses", "") is None


def test_queries_do_not_require_county_for_distinct_towns():
    from app.services.facebook_group_discovery import discovery_query
    query = discovery_query("West Lancashire", "Burscough", "community")
    assert '"Burscough"' in query
    assert '"Lancashire"' not in query
    assert "noticeboard" in query
    assert '"Greater Manchester"' in discovery_query("Greater Manchester", "Leigh", "business")
