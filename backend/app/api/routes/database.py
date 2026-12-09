from fastapi import APIRouter, Depends

from app.security.auth import OrganizationScope, require_organization
from app.services.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    get_supabase_client,
    supabase_connection_diagnostics,
    unconfigured_migration_status,
)

router = APIRouter(prefix="/v1/database", tags=["database"])


@router.get("/status")
def database_status(
    _organization: OrganizationScope = Depends(require_organization),
):
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        return {
            "configured": False,
            "connection": "invalid_configuration",
            "schema_status": "unverified",
            "verification": "SUPABASE_URL must use HTTPS except for localhost",
            "required_environment_variables": [
                "SUPABASE_URL",
                "SUPABASE_SERVICE_ROLE_KEY",
            ],
        }
    if client is None:
        return unconfigured_migration_status()
    try:
        return client.migration_status()
    except SupabaseRequestError:
        return {
            "configured": True,
            "connection": "unavailable",
            "schema_status": "unverified",
            "verification": "Supabase could not be reached; migration state was not verified",
        }


@router.get("/diagnostics")
def database_diagnostics(
    _organization: OrganizationScope = Depends(require_organization),
):
    return supabase_connection_diagnostics()
