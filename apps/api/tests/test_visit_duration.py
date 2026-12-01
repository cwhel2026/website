from app.services.visit_duration import allocate_visit_minutes


def test_large_job_reserves_more_time_and_crew_is_person_hours():
    small = allocate_visit_minutes(2, 1, 120, 120)
    large = allocate_visit_minutes(16, 1, 120, 120)
    two_crew = allocate_visit_minutes(16, 2, 120, 120)
    assert small == (120, 120)
    assert sum(large) == 960
    assert sum(two_crew) == 480
    assert large[0] > small[0] and large[1] > small[1]


def test_round_up_without_shortening_configured_minimum():
    prep, coat = allocate_visit_minutes(7.1, 1, 180, 120)
    assert prep >= 180 and coat >= 120 and prep + coat >= 426
    assert prep % 15 == 0 and coat % 15 == 0
