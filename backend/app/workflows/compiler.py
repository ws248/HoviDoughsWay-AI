from app.workflows.models import WorkflowDefinition, WorkflowNode, WorkflowEdge

class WorkflowCompiler:
    def compile(self, instruction: str) -> WorkflowDefinition:
        # Deterministic V1.1 scaffold. Replace with structured OpenAI compilation later.
        nodes = [
            WorkflowNode(id="t1", kind="trigger", name="Inbound event", config={"instruction": instruction}),
            WorkflowNode(id="a1", kind="agent", name="AI qualify lead"),
            WorkflowNode(id="p1", kind="approval", name="Policy check"),
            WorkflowNode(id="c1", kind="connector", name="Take approved action"),
            WorkflowNode(id="m1", kind="measurement", name="Measure business outcome"),
        ]
        edges = [
            WorkflowEdge(source="t1", target="a1"),
            WorkflowEdge(source="a1", target="p1"),
            WorkflowEdge(source="p1", target="c1"),
            WorkflowEdge(source="c1", target="m1"),
        ]
        return WorkflowDefinition(
            name="Compiled Revenue Workflow",
            description=instruction,
            nodes=nodes,
            edges=edges,
        )
