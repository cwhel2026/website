"""Persistent financial evidence, not payroll execution or tax advice."""
from sqlalchemy import select
from app.models.compliance import TaxReserveSnapshot, ComplianceObligation
from app.models.freeagent_cache import FinancialReportRecord, FreeAgentResourceCache
from app.services.finance.freeagent_adapter import freeagent_status

async def director_memory(db):
    tax = (await db.scalars(select(TaxReserveSnapshot).order_by(
        TaxReserveSnapshot.computed_at.desc()).limit(30))).all()
    reports = (await db.scalars(select(FinancialReportRecord).order_by(
        FinancialReportRecord.generated_at.desc()).limit(24))).all()
    payroll = (await db.scalars(select(FreeAgentResourceCache).where(
        FreeAgentResourceCache.resource_key.like("payroll_%")).order_by(
        FreeAgentResourceCache.fetched_at.desc()).limit(5))).all()
    status = await freeagent_status(db)
    return {
        "tax_history": [{"date": x.computed_at.isoformat(), "corporation_tax_gbp": x.corporation_tax_gbp,
            "vat_gbp": x.vat_provision_gbp, "paye_gbp": x.paye_provision_gbp,
            "provisional": x.is_provisional, "rule_version": x.rule_version} for x in tax],
        "financial_reports": [{"id": str(x.id), "period": x.period, "title": x.title,
            "generated_at": x.generated_at.isoformat()} for x in reports],
        "payroll_cache": [{"key": x.resource_key, "fetched_at": x.fetched_at.isoformat()} for x in payroll],
        "freeagent_connected": status.can_sync,
        "last_sync_at": status.last_sync_at.isoformat() if status.last_sync_at else None,
        "payroll_guidance": ["Confirm director appointment, PAYE registration, tax code, prior pay and director NI method.",
            "Use FreeAgent payroll for actual calculations, payslips and RTI.",
            "Check irregular payment and no-payment reporting requirements with accountant.",
            "No salary, dividend or filing authorised by this report."],
        "deadline_warning": "Existing calculated calendar dates require verification against Companies House and HMRC before reliance.",
        "basis": "Historical stored estimates and report references; not verified liabilities or cash reserves."
    }
