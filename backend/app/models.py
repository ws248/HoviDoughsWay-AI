from typing import Any
from pydantic import BaseModel, Field
class ActionRequest(BaseModel):
    action_type:str
    amount_usd:float|None=None
    payload:dict[str,Any]=Field(default_factory=dict)
class PolicyDecision(BaseModel):
    allowed:bool
    requires_approval:bool
    reason:str
