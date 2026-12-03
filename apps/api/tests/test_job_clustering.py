from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as S
from app.models.jobs import AppointmentType, AppointmentStatus
from app.services.job_clustering import nearby_pairs, coating_review


def test_nearby_pairs_exclude_same_job_and_missing_coordinates():
    now = datetime.now(UTC)
    def appt(lat):
        return S(latitude=lat, longitude=-2.7, scheduled_start=now, appointment_type=AppointmentType.PREPARATION)
    j, k = S(id=1, reference="A"), S(id=2, reference="B")
    result = nearby_pairs([(appt(53.7), j), (appt(53.71), k), (appt(None), k)])
    assert len(result) == 1
    assert result[0]["same_day"]
    assert result[0]["straight_line_km"] < 2


def test_deadline_requires_confirmed_suitable_coating():
    now = datetime.now(UTC)
    j = S(reference="A", requires_two_stage=True, coating_completed_at=None, seven_day_target_date=now.date())
    a = S(appointment_type=AppointmentType.COATING, status=AppointmentStatus.CONFIRMED,
        scheduled_end=now, weather_suitable=None)
    assert coating_review(j, [a], now.date()) is not None
    a.weather_suitable = True
    assert coating_review(j, [a], now.date()) is None
