from typing import Any, Literal
from pydantic import BaseModel, Field

class WorkflowNode(BaseModel):
    id: str
    kind: Literal["trigger", "condition", "agent", "connector", "approval", "delay", "measurement"]
    name: str
    config: dict[str, Any] = Field(default_factory=dict)

class WorkflowEdge(BaseModel):
    source: str
    target: str
    condition: str | None = None

class WorkflowDefinition(BaseModel):
    name: str
    description: str = ""
    version: int = 1
    status: Literal["draft", "published", "paused"] = "draft"
    nodes: list[WorkflowNode]
    edges: list[WorkflowEdge]
