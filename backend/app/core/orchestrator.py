from datetime import datetime,timezone
from app.core.policy import PolicyEngine
class AutopilotOrchestrator:
    def __init__(self): self.policy=PolicyEngine()
    def next_action(self,stage:str)->str:
        return {"NEW":"scan_business","SCANNING":"calculate_score","QUALIFIED":"prepare_outreach","OUTREACH":"monitor_response","ENGAGED":"create_demo","DEMO":"generate_proposal","PROPOSAL":"await_decision","WON":"start_onboarding","ONBOARDING":"activate_client","LIVE":"monitor_revenue","RETENTION":"generate_roi_report"}.get(stage,"manual_review")
    def run_once(self):
        return {"ran_at":datetime.now(timezone.utc).isoformat(),"mode":"supervised","result":"control_plane_healthy"}
