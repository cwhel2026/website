from datetime import date
import pytest
from pydantic import ValidationError

from app.routers.facebook_groups import ConfirmedRules, GroupBulkImport, GroupImportItem
from app.services.facebook_rules_analysis import rule_suggestions
from app.services.facebook_group_discovery import group_url


def test_rule_text_extractor_requires_manual_review():
    result = rule_suggestions(
        "Business advertising only on Monday and Friday. One post per week. "
        "Admin approval required."
    )
    assert result["requires_manual_review"] is True
    assert result["status"] == "unverified_suggestions"
    assert result["days_mentioned"] == ["monday", "friday"]
    assert result["frequency_days_mentioned"] == 7
    assert result["admin_approval_mentioned"] is True


def test_rule_text_extractor_recognises_bans_without_auto_approval():
    result = rule_suggestions("No business posts. No external links.")
    assert result["business_prohibition_mentioned"] is True
    assert result["external_link_prohibition_mentioned"] is True
    assert result["requires_manual_review"] is True


def test_confirmed_rules_require_explicit_permissions_and_evidence():
    with pytest.raises(ValidationError):
        ConfirmedRules(terms_summary="Posting only Monday.", source_evidence="Checked rules 2026-11-30")
    rules = ConfirmedRules(
        terms_summary="Business service posts permitted on Monday.",
        source_evidence="Personally checked on Facebook on 2026-11-30.",
        business_advertising_allowed=True,
        service_advertising_allowed=True,
        page_posts_allowed=True,
        shared_page_posts_allowed=True,
        permitted_days="Monday,Friday",
        max_post_frequency_days=7,
    )
    assert rules.permitted_days == "monday,friday"


def test_group_url_rejects_search_and_external_urls():
    assert group_url("https://www.facebook.com/groups/OrmskirkBuySell/") == "https://www.facebook.com/groups/ormskirkbuysell"
    assert group_url("https://www.facebook.com/groups/discover/") is None
    assert group_url("https://facebook.com.evil.test/groups/example") is None


def test_import_limit_prevents_oversized_batches():
    item = GroupImportItem(name="Test Group", facebook_url="https://facebook.com/groups/a")
    with pytest.raises(ValidationError):
        GroupBulkImport(groups=[item] * 251)
