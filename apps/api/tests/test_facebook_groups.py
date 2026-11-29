from app.routers.facebook_groups import derive_status, GroupIn

def test_group_status_requires_verified_advertising_permission():
    body = GroupIn(name="Test Group", facebook_url="https://facebook.com/groups/test")
    assert derive_status(body) == "needs_verification"

def test_group_status_ready_when_rules_allow_service():
    body = GroupIn(name="Test Group", facebook_url="https://facebook.com/groups/test",
                   business_advertising_allowed=True, service_advertising_allowed=True)
    assert derive_status(body) == "ready_to_post"

def test_group_status_conditional_for_admin_approval():
    body = GroupIn(name="Test Group", facebook_url="https://facebook.com/groups/test",
                   business_advertising_allowed=True, service_advertising_allowed=True,
                   admin_approval_required=True)
    assert derive_status(body) == "conditional"

def test_group_status_blocks_prohibited_service():
    body = GroupIn(name="Test Group", facebook_url="https://facebook.com/groups/test",
                   business_advertising_allowed=True, service_advertising_allowed=False)
    assert derive_status(body) == "do_not_post"
