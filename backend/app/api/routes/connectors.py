from fastapi import APIRouter, Depends
from app.security.auth import OrganizationScope, require_organization
from app.connectors.registry import PLANNED_CONNECTORS

router = APIRouter(prefix="/v1/connectors", tags=["connectors"])

@router.get("")
def connectors(
    _organization: OrganizationScope = Depends(require_organization),
):
    return {"planned": PLANNED_CONNECTORS}
