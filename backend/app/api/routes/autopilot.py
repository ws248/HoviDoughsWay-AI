import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.orchestrator import AutopilotOrchestrator
from app.security.auth import OrganizationScope, require_organization
from app.services.dashboard import dashboard_from_supabase
from app.services.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    get_supabase_client,
)

router = APIRouter(prefix="/v1/autopilot", tags=["autopilot"])
orchestrator = AutopilotOrchestrator()
logger = logging.getLogger(__name__)


class DashboardMetrics(BaseModel):
    scanned: int
    qualified: int
    clients: int
    revenue: int
    mrr: int


class PipelineCounts(BaseModel):
    scanning: int
    qualified: int
    outreach: int
    engaged: int
    demo: int
    proposal: int
    onboarding: int
    live: int
    retention: int


class ActivityItem(BaseModel):
    time: str
    message: str
    status: Literal["complete", "engaged", "approval"]


class AutopilotStatus(BaseModel):
    mode: Literal["supervised"]
    data_source: Literal["supabase"]
    system_health: int
    agents_working: int
    approvals_needed: int
    metrics: DashboardMetrics
    pipeline: PipelineCounts
    activity: list[ActivityItem]


class ApprovalItem(BaseModel):
    id: str
    action_type: str
    summary: str
    status: str
    created_at: str


class ApprovalList(BaseModel):
    data_source: Literal["supabase"]
    approvals: list[ApprovalItem]


@router.get("/status", response_model=AutopilotStatus)
def status(
    organization: OrganizationScope = Depends(require_organization),
) -> AutopilotStatus:
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Dashboard data is unavailable because Supabase is not configured.",
        ) from None
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Dashboard data is unavailable because Supabase is not configured.",
        )

    try:
        return AutopilotStatus.model_validate(
            dashboard_from_supabase(client, organization.organization_id)
        )
    except SupabaseRequestError as error:
        logger.warning(
            "Supabase dashboard read failed (status=%s); no dashboard data returned",
            error.status_code,
        )
        raise HTTPException(
            status_code=502,
            detail="Could not load dashboard data for this organization.",
        ) from None


@router.get("/approvals", response_model=ApprovalList)
def approvals(
    organization: OrganizationScope = Depends(require_organization),
) -> ApprovalList:
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Approvals are unavailable because Supabase is not configured correctly.",
        ) from None
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Approvals require Supabase; demo approval records are not shown.",
        )

    try:
        rows = client.read_rows(
            "approvals",
            ("id", "action_type", "summary", "status", "created_at"),
            filters={"organization_id": f"eq.{organization.organization_id}"},
            order="created_at.desc",
            limit=100,
        )
    except SupabaseRequestError as error:
        logger.warning(
            "Supabase approval read failed (status=%s); approval list unavailable",
            error.status_code,
        )
        raise HTTPException(
            status_code=502,
            detail="Could not load approvals from Supabase. Please try again.",
        ) from None

    return ApprovalList.model_validate({"data_source": "supabase", "approvals": rows})


@router.post("/run-once")
def run_once(
    _organization: OrganizationScope = Depends(require_organization),
):
    return orchestrator.run_once()
