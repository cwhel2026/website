from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.models.crm import Customer, Enquiry, CustomerProperty, OwnerFollowUp
from app.models.jobs import Job, Appointment, AppointmentStatus, AppointmentType
from app.models.quotation import Quotation
from app.models.notifications import NotificationOutbox, OutboxStatus
from app.models.agents import AgentProfile
from app.models.audit import AuditEvent
from app.models.approvals import ApprovalRequest
from app.models.communications import OutboundMessage
from app.services.notifications.customer_requests import queue_acknowledgement
from app.services.notifications.workspace_outbox import deliver_workspace_notification, recover_stale
from app.services.ai.customer_actions import run_customer_tool

@pytest_asyncio.fixture
async def setup(monkeypatch):
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as conn:
        for model in (Customer, CustomerProperty, Enquiry, Quotation, OwnerFollowUp, NotificationOutbox, AgentProfile, AuditEvent, ApprovalRequest, OutboundMessage, Job, Appointment):
            await conn.run_sync(lambda c, m=model: m.__table__.create(c))
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = NS(global_emergency_stop=False, customer_request_email_enabled=True, workspace_booking_delivery_enabled=False, google_workspace_email='bookings@surfacecoat.co.uk', telegram_alert_chat_ids=[123])
    for module in ('notifications.workspace_outbox','ai.customer_actions','notifications.approved_replies'):
        monkeypatch.setattr('app.services.'+module+'.get_settings', lambda: settings)
    monkeypatch.setattr('app.services.notifications.workspace_outbox.access_token', AsyncMock(return_value='test'))
    async with factory() as db:
        c = Customer(email='customer@example.co.uk', full_name='A Customer', consent_service_messages=True)
        db.add(c); await db.flush()
        e = Enquiry(customer_id=c.id, intention='ready_to_book');db.add(e);await db.flush()
        q = Quotation(reference='SC-TEST-123', customer_id=c.id, enquiry_id=e.id, surface_type='tarmac',total_area_sqm=100, subtotal_ex_vat_gbp=950, vat_gbp=0, total_inc_vat_gbp=950,estimated_labour_hours=8, estimated_materials_gbp=200, estimated_travel_gbp=20, estimated_contribution_gbp=400)
        db.add(q);db.add(AgentProfile(slug='personal_assistant',name='Alex'));await db.flush();e.quotation_id=q.id;await db.commit()
        yield db,factory,c,e,q,settings
    await engine.dispose()

async def queue(db,c,e,q):
    return await queue_acknowledgement(db,quotation=q,enquiry=e,customer=c,prop=NS(postcode='PR1 1AA'),service=NS(name='Tarmac restoration'),breakdown={'volume_discount':{'percent':5,'original_gbp':1000,'final_gbp':950,'saving_gbp':50}})

@pytest.mark.parametrize('intention',['ready_to_book','callback_requested','estimate_requested','repair_review_requested','flexible_booking'])
@pytest.mark.asyncio
async def test_requests_are_durable_idempotent_and_truthful(setup,monkeypatch,intention):
    db,factory,c,e,q,_=setup;e.intention=intention
    row=await queue(db,c,e,q);await db.commit()
    assert (await queue(db,c,e,q)).id==row.id
    assert await db.scalar(select(func.count()).select_from(NotificationOutbox))==1
    assert e.email_delivery=='queued'
    assert 'not a confirmed appointment' in row.body and '£950.00' in row.body and '5%' in row.body
    send=AsyncMock(return_value={'id':'gmail-123'});monkeypatch.setattr('app.services.google_workspace.WorkspaceClient.send_email',send)
    assert await deliver_workspace_notification(factory,row.id)=='delivered'
    assert await deliver_workspace_notification(factory,row.id)=='not_pending'
    assert send.await_count==1 and send.call_args.args[0]=='bookings@surfacecoat.co.uk'
    await db.refresh(e);assert e.email_delivery=='sent'

@pytest.mark.asyncio
async def test_uncertain_sends_and_crashes_need_review(setup,monkeypatch):
    db,factory,c,e,q,_=setup;row=await queue(db,c,e,q);await db.commit()
    send=AsyncMock(side_effect=httpx.ReadTimeout('uncertain'));monkeypatch.setattr('app.services.google_workspace.WorkspaceClient.send_email',send)
    assert await deliver_workspace_notification(factory,row.id)=='failed'
    await db.refresh(row);assert (await queue(db,c,e,q)).status==OutboxStatus.FAILED
    row.status=OutboxStatus.SENDING;row.updated_at=datetime.now(UTC)-timedelta(minutes=11);await db.commit()
    assert await recover_stale(db)==1 and row.status==OutboxStatus.FAILED and send.await_count==1

@pytest.mark.asyncio
async def test_connection_outage_and_stop(setup,monkeypatch):
    db,factory,c,e,q,settings=setup;row=await queue(db,c,e,q);await db.commit()
    monkeypatch.setattr('app.services.notifications.workspace_outbox.access_token',AsyncMock(side_effect=ValueError('not connected')))
    assert await deliver_workspace_notification(factory,row.id)=='connection_unavailable'
    await db.refresh(row);await db.refresh(e)
    assert row.status==OutboxStatus.PENDING and row.scheduled_for and e.email_delivery=='queued'
    settings.global_emergency_stop=True
    assert await deliver_workspace_notification(factory,row.id)=='disabled'

@pytest.mark.asyncio
async def test_rollback_and_test_records(setup):
    db,_,c,e,q,_=setup;e.message="Updated request";await db.flush();await queue(db,c,e,q);await db.rollback()
    assert await db.scalar(select(func.count()).select_from(NotificationOutbox))==0
    await db.refresh(c);await db.refresh(e);await db.refresh(q);q.is_test=True
    assert await queue(db,c,e,q) is None

@pytest.mark.asyncio
async def test_employee_reply_requires_approval(setup,monkeypatch):
    from app.services.notifications.approved_replies import decide_reply
    db,factory,c,e,q,_=setup
    args={'quotation_reference':q.reference,'subject':'Your enquiry','body':'Hello, please let us know a convenient time to discuss your request.'}
    assert 'error' in await run_customer_tool(db,'draft_customer_reply',args,'personal_assistant',None)
    ctx={'chat_id':123,'request_id':55}
    result=await run_customer_tool(db,'draft_customer_reply',args,'personal_assistant',ctx)
    assert result['sent'] is False
    assert (await run_customer_tool(db,'draft_customer_reply',args,'personal_assistant',ctx))['duplicate']
    assert await db.scalar(select(func.count()).select_from(NotificationOutbox))==0
    approval=await db.scalar(select(ApprovalRequest));assert args['body'] in approval.summary
    await decide_reply(db,approval,True);await db.commit();row=await db.scalar(select(NotificationOutbox))
    send=AsyncMock(return_value={'id':'reply-1'});monkeypatch.setattr('app.services.google_workspace.WorkspaceClient.send_email',send)
    assert await deliver_workspace_notification(factory,row.id)=='delivered'
    assert await deliver_workspace_notification(factory,row.id)=='not_pending'
    assert send.await_count==1

@pytest.mark.asyncio
async def test_followup_is_scoped_and_preserves_price(setup):
    db,_,c,e,q,_=setup
    task=OwnerFollowUp(enquiry_id=e.id,quotation_id=q.id,customer_id=c.id,kind='ready_to_book',title='Call customer');db.add(task);await db.flush()
    ctx={'chat_id':123,'request_id':66}
    args={'quotation_reference':q.reference,'followup_id':str(task.id),'status':'completed','outcome':'Owner called and discussed repairs','due_at':None}
    result=await run_customer_tool(db,'update_customer_followup',args,'personal_assistant',ctx)
    assert result['saved'] and task.status=='completed' and task.completed_at and q.total_inc_vat_gbp==950
    args['quotation_reference']='SC-NOPE'
    assert 'error' in await run_customer_tool(db,'update_customer_followup',args,'personal_assistant',ctx)


@pytest.mark.asyncio
async def test_revoked_customer_permission_blocks_approved_send(setup,monkeypatch):
    from app.services.notifications.approved_replies import decide_reply
    db,factory,c,e,q,_=setup
    result=await run_customer_tool(db,'draft_customer_reply',{'quotation_reference':q.reference,'subject':'Your request','body':'Please tell us a suitable time to discuss this job.'},'personal_assistant',{'chat_id':123,'request_id':90})
    await decide_reply(db,await db.scalar(select(ApprovalRequest)),True)
    c.consent_service_messages=False;await db.commit()
    row=await db.scalar(select(NotificationOutbox))
    send=AsyncMock();monkeypatch.setattr('app.services.google_workspace.WorkspaceClient.send_email',send)
    assert await deliver_workspace_notification(factory,row.id)=='cancelled'
    send.assert_not_awaited()

@pytest.mark.asyncio
async def test_field_start_requires_confirmed_today_and_checked_conditions(setup):
    from fastapi import HTTPException
    from app.routers.jobs import start_visit, StartVisitIn
    db,_,c,e,q,_=setup
    job=Job(reference='JOB-TEST',customer_id=c.id,quotation_id=q.id,status='preparation_scheduled')
    db.add(job);await db.flush()
    visit=Appointment(job_id=job.id,appointment_type=AppointmentType.PREPARATION,status=AppointmentStatus.PROVISIONAL,scheduled_start=datetime.now(UTC),scheduled_end=datetime.now(UTC)+timedelta(hours=2))
    db.add(visit);await db.flush()
    user=NS(id=c.id)
    with pytest.raises(HTTPException):
        await start_visit(job.id,visit.id,StartVisitIn(access_and_conditions_checked=True),db,user)
    visit.status=AppointmentStatus.CONFIRMED
    with pytest.raises(HTTPException):
        await start_visit(job.id,visit.id,StartVisitIn(access_and_conditions_checked=False),db,user)
    assert (await start_visit(job.id,visit.id,StartVisitIn(access_and_conditions_checked=True),db,user))['status']=='in_progress'
    assert (await start_visit(job.id,visit.id,StartVisitIn(access_and_conditions_checked=True),db,user))['status']=='in_progress'

@pytest.mark.asyncio
async def test_customer_search_finds_records_beyond_first_page(setup):
    from app.routers.crm import list_customers
    db,_,c,e,q,_=setup
    db.add_all([Customer(full_name=f'Customer {i}',email=f'person{i}@example.co.uk') for i in range(205)])
    await db.commit()
    first=await list_customers(db,None,search='',offset=0,limit=200)
    second=await list_customers(db,None,search='',offset=200,limit=200)
    assert len(first)==200 and len(second)==6
    found=await list_customers(db,None,search='person204@',offset=0,limit=50)
    assert len(found)==1 and found[0].email=='person204@example.co.uk'
    assert await list_customers(db,None,search='%',offset=0,limit=50)==[]

@pytest.mark.asyncio
async def test_disabled_bookings_do_not_starve_customer_acknowledgements(setup, monkeypatch):
    from app.services.notifications.outbox import enqueue_notification
    from app.services.notifications.workspace_outbox import process_workspace_outbox
    db, factory, c, e, q, _ = setup
    for i in range(31):
        await enqueue_notification(db, channel='workspace_email', category='booking_confirmation', title='Booking', body='Pending', dedupe_key=f'booking:{i}')
    await queue(db, c, e, q)
    await db.commit()
    send = AsyncMock(return_value={'id': 'ack'})
    monkeypatch.setattr('app.services.google_workspace.WorkspaceClient.send_email', send)
    assert await process_workspace_outbox(factory) == 1
    assert send.await_count == 1

@pytest.mark.asyncio
async def test_malformed_saved_reference_is_failed_without_send(setup, monkeypatch):
    import json
    db, factory, c, e, q, _ = setup
    row = await queue(db, c, e, q)
    payload = json.loads(row.payload_json)
    payload['quotation_id'] = 'invalid'
    row.payload_json = json.dumps(payload)
    await db.commit()
    send = AsyncMock()
    monkeypatch.setattr('app.services.google_workspace.WorkspaceClient.send_email', send)
    assert await deliver_workspace_notification(factory, row.id) == 'failed'
    send.assert_not_awaited()
