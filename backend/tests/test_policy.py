from app.core.policy import PolicyEngine
from app.models import ActionRequest
def test_safe_action():
    r=PolicyEngine().evaluate(ActionRequest(action_type="scan_business"))
    assert r.allowed and not r.requires_approval
def test_risky_action():
    r=PolicyEngine().evaluate(ActionRequest(action_type="pricing_override"))
    assert r.requires_approval
