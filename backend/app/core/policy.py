from app.config import settings
from app.models import ActionRequest, PolicyDecision
HIGH_RISK={"banking_change","delete_customer_data","binding_contract_change","large_refund","pricing_override","mass_outreach_override"}
class PolicyEngine:
    def evaluate(self,a:ActionRequest)->PolicyDecision:
        if a.action_type in HIGH_RISK:
            return PolicyDecision(allowed=True,requires_approval=True,reason="Owner approval required.")
        if a.amount_usd is not None and a.amount_usd>settings.owner_approval_threshold_usd:
            return PolicyDecision(allowed=True,requires_approval=True,reason="Amount exceeds approval threshold.")
        if a.action_type=="outreach_batch" and int(a.payload.get("count",0))>settings.max_daily_outreach:
            return PolicyDecision(allowed=True,requires_approval=True,reason="Outreach exceeds daily limit.")
        return PolicyDecision(allowed=True,requires_approval=False,reason="Within supervised-autonomy policy.")
