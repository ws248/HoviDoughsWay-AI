import pytest
from fastapi import HTTPException

from app.api.routes.autopilot import approvals
from app.security.auth import OrganizationScope
from app.services.supabase import SupabaseRequestError

ORG_ID = "00000000-0000-4000-8000-000000000002"
ORGANIZATION = OrganizationScope(
    user_id="00000000-0000-4000-8000-000000000001",
    organization_id=ORG_ID,
    role="owner",
)


class FakeSupabaseClient:
    def __init__(self, rows=None, error=None):
        self.rows = rows or []
        self.error = error
        self.call = None

    def read_rows(self, table, columns, **kwargs):
        self.call = (table, columns, kwargs)
        if self.error:
            raise self.error
        return self.rows


def test_approvals_reads_only_approval_fields_from_supabase(monkeypatch):
    row = {
        "id": "approval-1",
        "action_type": "SEND_PROPOSAL",
        "summary": "Proposal awaiting review",
        "status": "PENDING",
        "created_at": "2026-10-21T12:00:00Z",
    }
    client = FakeSupabaseClient([row])
    monkeypatch.setattr("app.api.routes.autopilot.get_supabase_client", lambda: client)

    result = approvals(organization=ORGANIZATION)

    assert result.data_source == "supabase"
    assert [item.model_dump() for item in result.approvals] == [row]
    assert client.call == (
        "approvals",
        ("id", "action_type", "summary", "status", "created_at"),
        {
            "filters": {"organization_id": f"eq.{ORG_ID}"},
            "order": "created_at.desc",
            "limit": 100,
        },
    )


def test_approvals_fails_explicitly_when_supabase_is_not_configured(monkeypatch):
    monkeypatch.setattr("app.api.routes.autopilot.get_supabase_client", lambda: None)

    with pytest.raises(HTTPException) as error:
        approvals(organization=ORGANIZATION)

    assert error.value.status_code == 503
    assert "demo approval records are not shown" in error.value.detail


def test_approvals_reports_supabase_read_errors_without_demo_fallback(monkeypatch):
    client = FakeSupabaseClient(error=SupabaseRequestError(status_code=403))
    monkeypatch.setattr("app.api.routes.autopilot.get_supabase_client", lambda: client)

    with pytest.raises(HTTPException) as error:
        approvals(organization=ORGANIZATION)

    assert error.value.status_code == 502
    assert "Could not load approvals from Supabase" in error.value.detail
