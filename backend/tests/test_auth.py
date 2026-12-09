from fastapi.testclient import TestClient
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

from app.api.routes import autopilot, scanner
from app.main import app
from app.security import auth as auth_security
from app.security.auth import InvalidAccessToken, VerifiedUser

USER_A = "00000000-0000-4000-8000-000000000001"
ORG_A = "00000000-0000-4000-8000-000000000002"
ORG_B = "00000000-0000-4000-8000-000000000003"


class FakeOrganizationClient:
    def __init__(self, memberships=None):
        self.memberships = memberships if memberships is not None else [
            {
                "user_id": USER_A,
                "organization_id": ORG_A,
                "role": "owner",
                "status": "active",
            }
        ]
        self.read_calls = []
        self.inserted = []

    def read_rows(self, table, columns, *, filters=None, order=None, limit=None):
        self.read_calls.append((table, filters, order, limit))
        if table == "organization_memberships":
            if filters != {"user_id": f"eq.{USER_A}", "status": "eq.active"}:
                return []
            return self.memberships
        if table == "organizations":
            return [{"id": ORG_A, "name": "Authorized Test Business"}]
        if table == "approvals":
            return [{
                "id": "approval-a",
                "action_type": "TEST_REVIEW",
                "summary": "Authorized organization approval",
                "status": "PENDING",
                "created_at": "2026-10-21T12:00:00Z",
            }]
        if table == "revenue_events":
            return []
        if table == "activity_logs":
            return []
        return []

    def insert_row(self, table, payload):
        self.inserted.append((table, payload))
        return {
            "id": "00000000-0000-4000-8000-000000000010",
            "created_at": "2026-10-21T12:00:00Z",
        }


def authorization(organization_id=ORG_A):
    return {
        "Authorization": "Bearer valid-test-access-token",
        "X-Organization-ID": organization_id,
    }


def install_mock_auth(monkeypatch, fake_client, *, expired=False):
    def verify(token):
        if expired or token != "valid-test-access-token":
            raise InvalidAccessToken
        return VerifiedUser(user_id=USER_A, email="owner@example.test")

    monkeypatch.setattr(auth_security, "verify_supabase_access_token", verify)
    monkeypatch.setattr(auth_security, "get_supabase_client", lambda: fake_client)
    monkeypatch.setattr(autopilot, "get_supabase_client", lambda: fake_client)
    monkeypatch.setattr(scanner, "get_supabase_client", lambda: fake_client)


def scan_body():
    return {
        "business_name": "Fictional Test Roofing",
        "website": "https://example.test",
        "industry": "Roofing",
        "estimated_missed_calls_per_month": 10,
        "average_customer_job_value": "500.00",
        "close_rate": "0.25",
        "recovery_rate": "0.50",
    }


def test_business_routes_reject_requests_without_a_bearer_token():
    client = TestClient(app)
    protected_requests = [
        ("GET", "/v1/autopilot/status", None),
        ("GET", "/v1/autopilot/approvals", None),
        ("POST", "/v1/scanner/scan", scan_body()),
        ("POST", "/v1/scanner/estimate", {"business_name": "Private"}),
        ("POST", "/v1/autopilot/run-once", None),
        ("GET", "/v1/database/status", None),
        ("GET", "/v1/database/diagnostics", None),
        ("GET", "/v1/connectors", None),
        ("POST", "/v1/workflows/compile", {"instruction": "test"}),
        ("GET", "/v1/auth/organizations", None),
    ]

    for method, path, body in protected_requests:
        response = client.request(method, path, json=body)
        assert response.status_code == 401, (method, path, response.text)


def test_access_token_is_validated_with_supabase_auth_user_endpoint(monkeypatch):
    monkeypatch.setattr(auth_security.settings, "supabase_url", "https://auth-test.supabase.co")
    monkeypatch.setattr(auth_security.settings, "supabase_anon_key", "test-anon-key")
    monkeypatch.setattr(auth_security.settings, "supabase_publishable_key", "")
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return (
                b'{"id":"00000000-0000-4000-8000-000000000001",'
                b'"email":"owner@example.test"}'
            )

    def fake_urlopen(request, *, timeout, context):
        captured["url"] = request.full_url
        captured["headers"] = {
            name.lower(): value for name, value in request.header_items()
        }
        captured["timeout"] = timeout
        assert context is not None
        return Response()

    monkeypatch.setattr(auth_security, "urlopen", fake_urlopen)
    user = auth_security.verify_supabase_access_token("opaque-test-token")

    assert user.user_id == USER_A
    assert user.email == "owner@example.test"
    assert captured["url"] == "https://auth-test.supabase.co/auth/v1/user"
    assert captured["headers"]["authorization"] == "Bearer opaque-test-token"
    assert captured["headers"]["apikey"] == "test-anon-key"
    assert captured["timeout"] == 5


def test_supabase_auth_401_is_treated_as_an_expired_or_invalid_session(monkeypatch):
    monkeypatch.setattr(auth_security.settings, "supabase_url", "https://auth-test.supabase.co")
    monkeypatch.setattr(auth_security.settings, "supabase_anon_key", "test-anon-key")
    monkeypatch.setattr(auth_security.settings, "supabase_publishable_key", "")

    def fake_urlopen(request, *, timeout, context):
        raise HTTPError(request.full_url, 401, "unauthorized", {}, BytesIO(b""))

    monkeypatch.setattr(auth_security, "urlopen", fake_urlopen)
    try:
        auth_security.verify_supabase_access_token("expired-test-token")
    except InvalidAccessToken:
        pass
    else:
        raise AssertionError("An expired access token must be rejected.")


def test_expired_supabase_session_is_rejected_before_membership_lookup(monkeypatch):
    fake = FakeOrganizationClient()
    install_mock_auth(monkeypatch, fake, expired=True)

    response = TestClient(app).get(
        "/v1/autopilot/approvals",
        headers=authorization(),
    )

    assert response.status_code == 401
    assert fake.read_calls == []


def test_signed_in_user_without_membership_receives_no_business_records(monkeypatch):
    fake = FakeOrganizationClient(memberships=[])
    install_mock_auth(monkeypatch, fake)

    response = TestClient(app).get(
        "/v1/autopilot/approvals",
        headers=authorization(),
    )

    assert response.status_code == 403
    assert not any(call[0] == "approvals" for call in fake.read_calls)


def test_authorized_approval_and_dashboard_reads_are_scoped_to_membership(monkeypatch):
    fake = FakeOrganizationClient()
    install_mock_auth(monkeypatch, fake)
    client = TestClient(app)

    approvals = client.get("/v1/autopilot/approvals", headers=authorization())
    dashboard = client.get("/v1/autopilot/status", headers=authorization())

    assert approvals.status_code == 200
    assert approvals.json()["approvals"][0]["id"] == "approval-a"
    assert dashboard.status_code == 200
    assert dashboard.json()["metrics"]["scanned"] == 0
    business_reads = [
        call for call in fake.read_calls
        if call[0] in {
            "approvals",
            "prospects",
            "clients",
            "agent_jobs",
            "revenue_events",
            "activity_logs",
        }
    ]
    assert business_reads
    assert all(call[1]["organization_id"] == f"eq.{ORG_A}" for call in business_reads)


def test_forged_organization_header_cannot_read_or_write_another_business(monkeypatch):
    fake = FakeOrganizationClient()
    install_mock_auth(monkeypatch, fake)
    client = TestClient(app)

    read_response = client.get(
        "/v1/autopilot/approvals",
        headers=authorization(ORG_B),
    )
    write_response = client.post(
        "/v1/scanner/scan",
        headers=authorization(ORG_B),
        json=scan_body(),
    )

    assert read_response.status_code == 403
    assert write_response.status_code == 403
    assert not any(call[0] == "approvals" for call in fake.read_calls)
    assert fake.inserted == []


def test_forged_body_organization_id_is_rejected_and_authorized_scan_uses_membership(monkeypatch):
    fake = FakeOrganizationClient()
    install_mock_auth(monkeypatch, fake)
    client = TestClient(app)

    forged_body = {**scan_body(), "organization_id": ORG_B}
    rejected = client.post(
        "/v1/scanner/scan",
        headers=authorization(),
        json=forged_body,
    )
    saved = client.post(
        "/v1/scanner/scan",
        headers=authorization(),
        json=scan_body(),
    )

    assert rejected.status_code == 422
    assert saved.status_code == 201
    assert fake.inserted[0][1]["organization_id"] == ORG_A
    assert saved.json()["id"] == "00000000-0000-4000-8000-000000000010"


def test_reviewed_migration_disallows_authenticated_membership_writes():
    migration = (
        Path(__file__).resolve().parents[2]
        / "supabase"
        / "migrations"
        / "003_auth_organization_memberships.sql"
    ).read_text().lower()

    assert (
        "revoke all on table public.organization_memberships "
        "from public, anon, authenticated"
    ) in migration
    assert "grant select on table public.organization_memberships to authenticated" in migration
    assert "grant select on table public.organization_memberships to service_role" in migration
    assert "organization_memberships_select_self" in migration
    assert "for insert to authenticated" not in migration
    assert "for update to authenticated" not in migration
