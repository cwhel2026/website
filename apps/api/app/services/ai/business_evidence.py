"""Read-only evidence for employee decisions."""
from dataclasses import asdict
from sqlalchemy import func, select
from app.models.marketing_ops import CommercialProspect
from app.models.jobs import Job, JobStatus
from app.models.quotation import Quotation
from app.services.finance.profitability import job_profitability

async def commercial_pipeline_evidence(db):
    rows = (await db.execute(select(CommercialProspect.pipeline_stage, func.count()).group_by(CommercialProspect.pipeline_stage))).all()
    review = await db.scalar(select(func.count()).select_from(CommercialProspect).where(CommercialProspect.opt_out.is_(False), CommercialProspect.contact_email.is_(None)))
    return {"stages": {stage.value: count for stage, count in rows}, "missing_contact_email": review or 0, "basis": "Recorded pipeline stages, not independently verified contact eligibility or predicted sales."}

async def completed_job_cost_evidence(db):
    ids = (await db.scalars(select(Job.id).join(Quotation, Job.quotation_id == Quotation.id).where(Job.status == JobStatus.COMPLETED, Quotation.is_test.is_(False)).order_by(Job.id).limit(20))).all()
    results = []
    for ident in ids:
        row = await job_profitability(db, ident)
        if row:
            results.append(asdict(row))
    return {"jobs": results, "limit": 20, "basis": "Sample of completed non-test jobs; recorded costs may omit labour and overheads. Not realised net profit."}
