from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.security.auth import OrganizationScope, require_organization
from app.workflows.compiler import WorkflowCompiler

router = APIRouter(prefix="/v1/workflows", tags=["workflows"])
compiler = WorkflowCompiler()

class CompileRequest(BaseModel):
    instruction: str

@router.post("/compile")
def compile_workflow(
    req: CompileRequest,
    _organization: OrganizationScope = Depends(require_organization),
):
    return compiler.compile(req.instruction).model_dump()
