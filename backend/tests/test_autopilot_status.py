import pytest
from fastapi import HTTPException

from app.api.routes.autopilot import status
from app.security.auth import OrganizationScope


def test_autopilot_status_does_not_expose_demo_data_when_supabase_is_missing(monkeypatch):
    monkeypatch.setattr("app.api.routes.autopilot.get_supabase_client", lambda: None)

    with pytest.raises(HTTPException) as error:
        status(
            organization=OrganizationScope(
                user_id="00000000-0000-4000-8000-000000000001",
                organization_id="00000000-0000-4000-8000-000000000002",
                role="owner",
            )
        )

    assert error.value.status_code == 503
    assert "not configured" in error.value.detail.lower()
