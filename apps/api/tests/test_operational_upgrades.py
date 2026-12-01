from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from fastapi import HTTPException
from app.services import scheduling_engine as scheduling
from app.models.jobs import AppointmentStatus as Status, AppointmentType as Kind

@pytest.mark.asyncio
async def test_multi_day_plan_splits_labour_and_preserves_drying(monkeypatch):
    start = datetime(2030, 4, 8, 8, tzinfo=UTC)  # Monday, London BST
    settings = NS(earliest_work_date=None, base_latitude=53, base_longitude=-2, travel_buffer_minutes=0,
        work_day_start=time(8), work_day_end=time(17), min_drying_hours=12, seven_day_coating_target_days=7)
    monkeypatch.setattr(scheduling, 'get_scheduling_settings', AsyncMock(return_value=settings))
    monkeypatch.setattr(scheduling, 'earliest_search_from', lambda *_: start)
    monkeypatch.setattr(scheduling, 'estimate_drive_minutes', lambda _: 0)
    forecast = [NS(forecast_time=start+timedelta(hours=i)) for i in range(168)]
    monkeypatch.setattr(scheduling, 'get_hourly_forecast', AsyncMock(return_value=(forecast, 'live', True)))
    monkeypatch.setattr('app.services.visit_duration.visit_durations', AsyncMock(return_value=(720, 720)))
    monkeypatch.setattr(scheduling, 'find_conflicts', AsyncMock(return_value=[]))
    monkeypatch.setattr(scheduling, 'score_window', lambda *_: NS(is_safe=True, score=90))
    job = NS(preparation_completed_at=None, customer_washed_already=False, seven_day_target_date=None)
    plan = await scheduling.propose_multi_day_plan(None, job=job, lat=53, lon=-2, product_profile=object())
    assert plan['complete'] and not plan['reserved']
    prep = [v for v in plan['visits'] if v['appointment_type']==Kind.PREPARATION]
    coat = [v for v in plan['visits'] if v['appointment_type']==Kind.COATING]
    assert len(prep)>=2 and len(coat)>=2
    assert sum((v['end']-v['start']).total_seconds()/60 for v in prep)==720
    assert coat[0]['start'] >= prep[-1]['end']+timedelta(hours=12)
    assert all(scheduling.slot_inside_working_hours(settings,v['start'],v['end']) for v in plan['visits'])
    monkeypatch.setattr(scheduling, 'find_conflicts', AsyncMock(return_value=['blocked']))
    blocked=await scheduling.propose_multi_day_plan(None,job=job,lat=53,lon=-2,product_profile=object())
    assert not blocked['complete'] and blocked['visits']==[]
    monkeypatch.setattr(scheduling, 'get_hourly_forecast', AsyncMock(return_value=(forecast,'simulation',False)))
    with pytest.raises(RuntimeError):
        await scheduling.propose_multi_day_plan(None,job=job,lat=53,lon=-2,product_profile=object())


def test_completion_requires_one_visit_and_rejects_future():
    from app.routers.jobs import select_visit_to_complete
    now=datetime.now(UTC)
    a=NS(id=uuid4(),appointment_type=Kind.PREPARATION,status=Status.IN_PROGRESS,scheduled_start=now-timedelta(hours=1))
    b=NS(id=uuid4(),appointment_type=Kind.PREPARATION,status=Status.CONFIRMED,scheduled_start=now+timedelta(days=1))
    job=NS(appointments=[a,b])
    with pytest.raises(HTTPException): select_visit_to_complete(job,Kind.PREPARATION,None,now)
    assert select_visit_to_complete(job,Kind.PREPARATION,a.id,now) is a
    assert b.status==Status.CONFIRMED
    with pytest.raises(HTTPException): select_visit_to_complete(job,Kind.PREPARATION,b.id,now)

@pytest.mark.asyncio
async def test_mailbox_verification_checks_identity_without_sending(monkeypatch):
    from app.routers import workspace
    from app.services.google_workspace import WorkspaceClient
    monkeypatch.setattr(workspace,'get_settings',lambda:NS(google_workspace_email='bookings@surfacecoat.co.uk'))
    monkeypatch.setattr(workspace.workspace_connection,'access_token',AsyncMock(return_value='token'))
    identity=AsyncMock(return_value={'verified_email':True,'email':'bookings@surfacecoat.co.uk'})
    monkeypatch.setattr(WorkspaceClient,'identity',identity)
    send=AsyncMock();monkeypatch.setattr(WorkspaceClient,'send_email',send)
    assert (await workspace.verify(None,None))['verified']
    identity.return_value={'verified_email':True,'email':'wrong@example.com'}
    assert not (await workspace.verify(None,None))['verified']
    send.assert_not_awaited()
