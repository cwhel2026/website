from datetime import date, timedelta
from types import SimpleNamespace
from app.models.marketing_ops import CommercialPipelineStage
from app.services.marketing.outreach_compliance import validate_outreach_eligibility

def prospect(**changes):
    data = dict(opt_out=False, pipeline_stage=CommercialPipelineStage.CONTACT_VERIFIED,
        contact_email="office@example.com", is_corporate_subscriber=True,
        lawful_basis="legitimate_interest", verified_on=date.today(),
        evidence_json={"contact_verification": {"reviewed_by": "owner", "source_url": "https://example.com/contact", "email": "office@example.com"}})
    return SimpleNamespace(**(data | changes))

def test_reviewed_contact():
    assert validate_outreach_eligibility(prospect())[0]

def test_legacy_contact_blocked():
    assert not validate_outreach_eligibility(prospect(evidence_json={}))[0]

def test_changed_email_blocked():
    assert not validate_outreach_eligibility(prospect(contact_email="other@example.com"))[0]

def test_expired_contact_blocked():
    assert not validate_outreach_eligibility(prospect(verified_on=date.today()-timedelta(days=91)))[0]

def test_opt_out_and_unknown_status_blocked():
    assert not validate_outreach_eligibility(prospect(opt_out=True))[0]
    assert not validate_outreach_eligibility(prospect(is_corporate_subscriber=None))[0]
    assert not validate_outreach_eligibility(prospect(pipeline_stage=CommercialPipelineStage.DO_NOT_CONTACT))[0]
