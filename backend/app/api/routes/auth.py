from typing import Any

from fastapi import APIRouter, Depends

from app.security.auth import VerifiedUser, organization_options, require_verified_user

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.get("/organizations")
def organizations(
    user: VerifiedUser = Depends(require_verified_user),
) -> dict[str, list[dict[str, Any]]]:
    return {"organizations": organization_options(user)}
