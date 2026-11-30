from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_init, worker_process_init

from app.config import get_settings

settings = get_settings()
broker = settings.celery_broker_url or settings.redis_url

celery_app = Celery(
    "revive_my_drive",
    broker=broker,
    backend=broker,
    include=["app.worker.tasks", "app.worker.heartbeat"],
    task_cls="app.worker.guard:GuardedTask",
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=300,
    task_time_limit=360,
    result_expires=86400,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "employee-accountability": {"task": "rmd.employee_accountability", "schedule": crontab(hour=7, minute=10), "options": {"expires": 1800}},
        "employee-work": {"task": "rmd.employee_work", "schedule": crontab(minute="*/5"), "options": {"expires": 240}},
        "scheduler-heartbeat": {
            "task": "rmd.scheduler_heartbeat",
            "schedule": crontab(minute="*"),
            "options": {"expires": 55},
        },
        "refresh-weather-hq": {
            "task": "rmd.refresh_weather_hq",
            "schedule": crontab(minute=0, hour="*/3"),
        },
        "appointment-weather-risk": {
            "task": "rmd.appointment_weather_risk",
            "schedule": crontab(minute=15, hour="*/1"),
        },
        "morning-briefing": {
            "task": "rmd.morning_briefing",
            "schedule": crontab(minute=30, hour=6),
        },
        "deliver-notifications": {
            "task": "rmd.deliver_notification_outbox",
            "schedule": crontab(minute="*/2"),
        },
        "freeagent-sync-daily": {
            "task": "rmd.freeagent_sync_incremental",
            "schedule": crontab(minute=20, hour=5),
        },
        "bookkeeping-categorize": {
            "task": "rmd.bookkeeping_categorize",
            "schedule": crontab(minute=40, hour="*/4"),
        },
        "financial-watchdog-daily": {
            "task": "rmd.financial_watchdog",
            "schedule": crontab(minute=0, hour=7),
        },
        "finance-report-daily": {
            "task": "rmd.finance_report_daily",
            "schedule": crontab(minute=45, hour=6),
        },
        "finance-report-weekly": {
            "task": "rmd.finance_report_weekly",
            "schedule": crontab(minute=0, hour=8, day_of_week="sun"),
        },
        "finance-report-monthly": {
            "task": "rmd.finance_report_monthly",
            "schedule": crontab(minute=0, hour=9, day_of_month=1),
        },
        "finance-report-annual-check": {
            "task": "rmd.finance_report_annual",
            "schedule": crontab(minute=15, hour=7),
        },
        "finance-task-centre-weekly": {
            "task": "rmd.finance_task_centre_notify",
            "schedule": crontab(minute=15, hour=8, day_of_week="mon"),
        },
        "marketing-prospect-research-daily": {
            "task": "rmd.marketing_prospect_research",
            "schedule": crontab(minute=30, hour=5),
        },
        "marketing-weekly-strategy": {
            "task": "rmd.marketing_weekly_strategy",
            "schedule": crontab(minute=0, hour=7, day_of_week="mon"),
        },
        "marketing-daily-brief": {
            "task": "rmd.marketing_daily_brief",
            "schedule": crontab(minute=15, hour=6),
        },
        "marketing-organic-sync": {
            "task": "rmd.marketing_organic_sync",
            "schedule": crontab(minute=45, hour="*/3"),
        },
        "facebook-group-discovery-daily": {"task": "rmd.facebook_group_discovery", "schedule": crontab(minute=10, hour=5), "options": {"expires": 1800}},
        "facebook-group-posting-brief": {"task": "rmd.facebook_group_posting_brief", "schedule": crontab(minute=35, hour=6), "options": {"expires": 1800}},
        "purge-quote-photos": {
            "task": "rmd.purge_quote_photos",
            "schedule": crontab(minute=10, hour=3),
        },
    },
    timezone="Europe/London",
)

@worker_init.connect
@worker_process_init.connect
def _use_unpooled_async_engine(**_):
    """Tasks call asyncio.run() per invocation; pooled asyncpg connections are bound to the
    loop that opened them, so worker processes must not reuse connections across runs."""
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app import database

    if isinstance(database.engine.pool, NullPool):
        return
    database.engine = create_async_engine(settings.database_url, poolclass=NullPool)
    database.SessionLocal.configure(bind=database.engine)
