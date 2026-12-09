import json
import ssl
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request as UrlRequest, urlopen
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.services.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    get_supabase_client,
    validate_supabase_url,
)

bearer_scheme = HTTPBearer(auto_error=False)


class InvalidAccessToken(Exception):
    """The Supabase Auth API rejected an access token."""


class SupabaseAuthUnavailable(Exception):
    """The Supabase Auth API could not validate a session."""


@dataclass(frozen=True)
class VerifiedUser:
    user_id: str
    email: str | None = None


@dataclass(frozen=True)
class OrganizationScope:
    user_id: str
    organization_id: str
    role: str


def verify_supabase_access_token(access_token: str) -> VerifiedUser:
    project_url = (settings.supabase_url or "").strip()
    api_key = (
        (settings.supabase_anon_key or "").strip()
        or (settings.supabase_publishable_key or "").strip()
    )
    if not project_url or not api_key or validate_supabase_url(project_url):
        raise SupabaseAuthUnavailable

    request = UrlRequest(
        f"{project_url.rstrip('/')}/auth/v1/user",
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(
            request,
            timeout=5,
            context=ssl.create_default_context(),
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 401:
            raise InvalidAccessToken from None
        raise SupabaseAuthUnavailable from None
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise SupabaseAuthUnavailable from None

    if not isinstance(payload, dict):
        raise InvalidAccessToken
    try:
        user_id = str(UUID(str(payload.get("id", ""))))
    except (ValueError, TypeError):
        raise InvalidAccessToken from None
    email = payload.get("email")
    return VerifiedUser(user_id=user_id, email=email if isinstance(email, str) else None)


def require_verified_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> VerifiedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="A valid Supabase access token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return verify_supabase_access_token(credentials.credentials)
    except InvalidAccessToken:
        raise HTTPException(
            status_code=401,
            detail="The Supabase session is invalid or expired. Sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except SupabaseAuthUnavailable:
        raise HTTPException(
            status_code=503,
            detail="Supabase Auth is unavailable; access could not be verified.",
        ) from None


def active_memberships(user: VerifiedUser) -> list[dict[str, str]]:
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Organization access is unavailable because Supabase is misconfigured.",
        ) from None
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Organization access is unavailable because Supabase is not configured.",
        )
    try:
        rows = client.read_rows(
            "organization_memberships",
            ("user_id", "organization_id", "role", "status"),
            filters={
                "user_id": f"eq.{user.user_id}",
                "status": "eq.active",
            },
        )
    except (SupabaseRequestError, ValueError):
        raise HTTPException(
            status_code=503,
            detail="Organization access is unavailable. Apply the reviewed membership migration.",
        ) from None

    memberships: list[dict[str, str]] = []
    for row in rows:
        if row.get("user_id") != user.user_id or row.get("status") != "active":
            continue
        role = row.get("role")
        if role not in {"owner", "member"}:
            continue
        try:
            organization_id = str(UUID(str(row.get("organization_id", ""))))
        except (ValueError, TypeError):
            continue
        memberships.append(
            {
                "user_id": user.user_id,
                "organization_id": organization_id,
                "role": role,
            }
        )
    return memberships


def require_organization(
    request: Request,
    user: VerifiedUser = Depends(require_verified_user),
) -> OrganizationScope:
    memberships = active_memberships(user)
    if not memberships:
        raise HTTPException(
            status_code=403,
            detail="This account is not assigned to a business organization.",
        )

    requested_id = request.headers.get("x-organization-id")
    if requested_id:
        try:
            requested_id = str(UUID(requested_id))
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=403,
                detail="The selected organization is not authorized.",
            ) from None
        membership = next(
            (
                item
                for item in memberships
                if item["organization_id"] == requested_id
            ),
            None,
        )
        if membership is None:
            raise HTTPException(
                status_code=403,
                detail="The selected organization is not authorized.",
            )
    elif len(memberships) == 1:
        membership = memberships[0]
    else:
        raise HTTPException(
            status_code=409,
            detail="Select one of your authorized organizations.",
        )

    return OrganizationScope(
        user_id=user.user_id,
        organization_id=membership["organization_id"],
        role=membership["role"],
    )


def organization_options(user: VerifiedUser) -> list[dict[str, Any]]:
    memberships = active_memberships(user)
    if not memberships:
        return []
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Organization access is unavailable because Supabase is misconfigured.",
        ) from None
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Organization access is unavailable because Supabase is not configured.",
        )
    organization_ids = [item["organization_id"] for item in memberships]
    try:
        rows = client.read_rows(
            "organizations",
            ("id", "name"),
            filters={"id": f"in.({','.join(organization_ids)})"},
        )
    except (SupabaseRequestError, ValueError):
        raise HTTPException(
            status_code=503,
            detail="Authorized organization details could not be loaded.",
        ) from None

    names = {str(row.get("id")): row.get("name") for row in rows}
    if any(organization_id not in names for organization_id in organization_ids):
        raise HTTPException(
            status_code=503,
            detail="Organization membership data is inconsistent.",
        )
    return [
        {
            "id": item["organization_id"],
            "name": str(names[item["organization_id"]]),
            "role": item["role"],
        }
        for item in memberships
    ]
