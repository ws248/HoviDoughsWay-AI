import errno
import socket
import ssl
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.routes import autopilot, database, scanner
from app.api.routes.scanner import ScanInput
from app.security.auth import OrganizationScope
from app.services.dashboard import dashboard_from_supabase
from app.services import supabase as supabase_service
from app.services.supabase import (
    MIGRATION_TABLES,
    TABLE_COLUMNS,
    SupabaseRequestError,
    SupabaseRestClient,
    classify_transport_error,
    supabase_connection_diagnostics,
    validate_supabase_url,
)

ORG_ID = "00000000-0000-4000-8000-000000000002"
ORGANIZATION = OrganizationScope(
    user_id="00000000-0000-4000-8000-000000000001",
    organization_id=ORG_ID,
    role="owner",
)


class FakeScanClient:
    def __init__(self):
        self.inserted_table = None
        self.inserted_payload = None

    def insert_row(self, table, payload):
        self.inserted_table = table
        self.inserted_payload = payload
        return {
            "id": "00000000-0000-4000-8000-000000000001",
            "created_at": "2026-10-05T14:20:00+00:00",
        }


class FakeDashboardClient:
    def read_rows(self, table, columns, *, filters=None, order=None, limit=None):
        records = {
            "inquiries": [{"status": "PENDING"}, {"status": "APPROVED"}],
            "prospects": [
                {"stage": "SCANNING"},
                {"stage": "QUALIFIED"},
                {"stage": "QUALIFIED"},
                {"stage": "OUTREACH"},
            ],
            "clients": [
                {"status": "LIVE", "monthly_fee": "1250.50"},
                {"status": "ONBOARDING", "monthly_fee": "200.00"},
            ],
            "agent_jobs": [
                {"status": "RUNNING"},
                {"status": "FAILED"},
                {"status": "COMPLETED"},
            ],
            "approvals": [
                {"status": "PENDING"},
                {"status": "APPROVED"},
            ],
            "revenue_events": [{"amount": "3000.00", "attribution_status": "CONFIRMED"}],
            "activity_logs": [
                {
                    "actor_name": "scanner",
                    "event_type": "PROSPECT_SCANNED",
                    "message": "Saved a manual revenue recovery scan.",
                    "created_at": "2026-10-05T14:20:00+00:00",
                }
            ],
        }
        result = records[table]
        if table == "revenue_events":
            assert filters == {
                "organization_id": f"eq.{ORG_ID}",
                "attribution_status": "eq.CONFIRMED",
            }
        else:
            assert filters == {"organization_id": f"eq.{ORG_ID}"}
        return result[:limit] if limit is not None else result


class UnavailableDashboardClient:
    def read_rows(self, table, columns, *, filters=None, order=None, limit=None):
        raise SupabaseRequestError(status_code=503)


def sample_scan():
    return ScanInput(
        business_name="Northstar Roofing",
        website="https://northstar.example",
        industry="Roofing",
        estimated_missed_calls_per_month=25,
        average_customer_job_value=Decimal("800.00"),
        close_rate=Decimal("0.35"),
        recovery_rate=Decimal("0.55"),
    )


def test_scan_calculation_records_assumptions_and_qualified_stage():
    calculated = scanner.calculate_scan(sample_scan())

    assert calculated["estimated_monthly_revenue_opportunity"] == Decimal("3850.00")
    assert calculated["revenue_recovery_score"] == 77
    assert calculated["stage"] == "QUALIFIED"
    assert calculated["assumptions"]["close_rate"] == 0.35
    assert calculated["assumptions"]["recovery_rate"] == 0.55
    assert calculated["assumptions"]["revenue_is_estimated_not_recovered"] is True


def test_scan_persists_only_a_prospect_and_returns_database_timestamp(monkeypatch):
    client = FakeScanClient()
    monkeypatch.setattr(scanner, "get_supabase_client", lambda: client)

    result = scanner.scan_business(sample_scan(), organization=ORGANIZATION)

    assert client.inserted_table == "prospects"
    assert client.inserted_payload["organization_id"] == ORG_ID
    assert client.inserted_payload["stage"] == "QUALIFIED"
    assert client.inserted_payload["revenue_recovery_score"] == 77
    assert client.inserted_payload["estimated_monthly_opportunity"] == 3850.0
    assert client.inserted_payload["metadata"]["assumptions"]["score_dollars_per_point"] == 50
    assert "created_at" not in client.inserted_payload
    assert result.id == "00000000-0000-4000-8000-000000000001"
    assert result.created_at == datetime(2026, 10, 5, 14, 20, tzinfo=timezone.utc)
    assert result.stage == "QUALIFIED"


def test_scan_without_supabase_returns_503_without_saving(monkeypatch):
    monkeypatch.setattr(scanner, "get_supabase_client", lambda: None)

    with pytest.raises(HTTPException) as error:
        scanner.scan_business(sample_scan(), organization=ORGANIZATION)

    assert error.value.status_code == 503
    assert "no prospect was saved" in error.value.detail


def test_scan_rates_are_validated_as_fractions():
    with pytest.raises(ValidationError):
        ScanInput(
            business_name="Northstar Roofing",
            website="https://northstar.example",
            industry="Roofing",
            estimated_missed_calls_per_month=25,
            average_customer_job_value=Decimal("800.00"),
            close_rate=Decimal("1.01"),
            recovery_rate=Decimal("0.55"),
        )


def test_dashboard_metrics_are_derived_from_supabase_rows():
    result = dashboard_from_supabase(FakeDashboardClient(), ORG_ID)

    assert result["data_source"] == "supabase"
    assert result["mode"] == "supervised"
    assert result["metrics"] == {
        "scanned": 4,
        "qualified": 2,
        "clients": 1,
        "revenue": 3000,
        "mrr": 1251,
    }
    assert result["pipeline"] == {
        "scanning": 1,
        "qualified": 2,
        "outreach": 1,
        "engaged": 0,
        "demo": 0,
        "proposal": 0,
        "onboarding": 1,
        "live": 1,
        "retention": 0,
    }
    assert result["agents_working"] == 1
    assert result["approvals_needed"] == 2
    assert result["system_health"] == 67
    assert result["activity"][0]["message"] == "Saved a manual revenue recovery scan."


def test_autopilot_status_uses_supabase_payload_when_configured(monkeypatch):
    monkeypatch.setattr(
        autopilot, "get_supabase_client", lambda: FakeDashboardClient()
    )

    result = autopilot.status(organization=ORGANIZATION)

    assert result.data_source == "supabase"
    assert result.metrics.scanned == 4
    assert result.metrics.qualified == 2
    assert result.metrics.revenue == 3000


def test_autopilot_status_fails_closed_when_supabase_is_unavailable(monkeypatch):
    monkeypatch.setattr(
        autopilot, "get_supabase_client", lambda: UnavailableDashboardClient()
    )

    with pytest.raises(HTTPException) as error:
        autopilot.status(organization=ORGANIZATION)

    assert error.value.status_code == 502
    assert "Could not load dashboard data" in error.value.detail


def test_database_status_reports_unverified_migrations_without_supabase(monkeypatch):
    monkeypatch.setattr(database, "get_supabase_client", lambda: None)

    result = database.database_status()

    assert result["connection"] == "not_configured"
    assert result["schema_status"] == "unverified"
    assert result["required_environment_variables"] == [
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
    ]
    assert [migration["file"] for migration in result["migrations"]] == list(
        MIGRATION_TABLES
    )


def test_database_access_allowlist_matches_both_migrations():
    assert set(TABLE_COLUMNS) == {
        table for tables in MIGRATION_TABLES.values() for table in tables
    }
    assert len(TABLE_COLUMNS) == 14


def test_database_allowlist_tables_are_defined_in_existing_sql_migrations():
    migration_directory = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
    for filename, tables in MIGRATION_TABLES.items():
        sql = (migration_directory / filename).read_text().lower()
        for table in tables:
            assert (f"create table if not exists public.{table}" in sql or f"create table public.{table}" in sql)


def test_schema_probe_checks_all_tables_without_reading_records(monkeypatch):
    client = SupabaseRestClient("https://unit-test.supabase.co", "mock-only")
    requests = []

    def fake_request(method, table, *, query=None, payload=None, extra_headers=None):
        requests.append((method, table, query))
        return [], {}

    monkeypatch.setattr(client, "_request", fake_request)
    result = client.migration_status()

    assert len(requests) == 14
    assert {table for _, table, _ in requests} == set(TABLE_COLUMNS)
    assert all(query["limit"] == "0" for _, _, query in requests)
    assert result["connection"] == "reachable"
    assert result["schema_status"] == "ready"
    assert all(migration["status"] == "schema_present" for migration in result["migrations"])


def test_schema_probe_reports_missing_migration_tables(monkeypatch):
    client = SupabaseRestClient("https://unit-test.supabase.co", "mock-only")

    def fake_request(method, table, *, query=None, payload=None, extra_headers=None):
        if table == "workflow_runs":
            raise SupabaseRequestError(status_code=404)
        return [], {}

    monkeypatch.setattr(client, "_request", fake_request)
    result = client.migration_status()

    assert result["schema_status"] == "incomplete"
    assert result["migrations"][1]["status"] == "missing_objects"
    assert result["migrations"][1]["tables"]["workflow_runs"] == "missing"


@pytest.mark.parametrize(
    ("key", "expects_authorization"),
    [
        ("sb_secret_", False),
        ("legacy-key-placeholder", True),
    ],
)
def test_supabase_key_type_uses_the_correct_auth_headers(
    monkeypatch, key, expects_authorization
):
    captured = {}

    class EmptyResponse:
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b"[]"

    def fake_urlopen(request, timeout, *, context):
        captured["headers"] = {
            name.lower(): value for name, value in request.header_items()
        }
        captured["tls_verified"] = (
            context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        )
        return EmptyResponse()

    monkeypatch.setattr(supabase_service, "urlopen", fake_urlopen)
    client = SupabaseRestClient("https://unit-test.supabase.co", key)

    client._request("GET", "prospects", query={"select": "id"})

    headers = captured["headers"]
    assert headers["apikey"] == key
    assert ("authorization" in headers) is expects_authorization
    assert captured["tls_verified"] is True
    if expects_authorization:
        assert headers["authorization"] == f"Bearer {key}"


def test_supabase_request_error_preserves_upstream_error_body(monkeypatch):
    response_body = b'{"message":"Invalid API key"}'

    def fake_urlopen(request, timeout, *, context):
        raise HTTPError(
            request.full_url,
            401,
            "Unauthorized",
            hdrs=None,
            fp=BytesIO(response_body),
        )

    monkeypatch.setattr(supabase_service, "urlopen", fake_urlopen)
    client = SupabaseRestClient("https://unit-test.supabase.co", "key-placeholder")

    with pytest.raises(SupabaseRequestError) as error:
        client._request("GET", "prospects", query={"select": "id", "limit": "0"})

    assert error.value.status_code == 401
    assert error.value.response_body == response_body.decode()


def test_supabase_request_classifies_invalid_header_encoding_without_echoing_value(
    monkeypatch,
):
    def fake_urlopen(request, timeout, *, context):
        raise UnicodeEncodeError(
            "latin-1", "test-only", 0, 1, "header contains unsupported characters"
        )

    monkeypatch.setattr(supabase_service, "urlopen", fake_urlopen)
    client = SupabaseRestClient(
        "https://unit-test.supabase.co", "test-only-service-role-marker"
    )

    with pytest.raises(SupabaseRequestError) as error:
        client._request("GET", "prospects", query={"select": "id", "limit": "0"})

    assert error.value.failure_category == "invalid_header_encoding"
    assert error.value.status_code is None
    assert "test-only-service-role-marker" not in str(error.value)


@pytest.mark.parametrize(
    ("project_url", "expected_error"),
    [
        ("https://project.supabase.co", None),
        ("http://localhost:54321", None),
        ("http://project.supabase.co", "https_required"),
        ("https://project.supabase.co/rest/v1", "project_origin_only"),
        ("not a url", "invalid_url_format"),
    ],
)
def test_supabase_url_format_validation(project_url, expected_error):
    assert validate_supabase_url(project_url) == expected_error


@pytest.mark.parametrize(
    ("error", "expected_category"),
    [
        (URLError(socket.gaierror(-2, "lookup failed")), "dns_resolution"),
        (
            URLError(ssl.SSLCertVerificationError("certificate rejected")),
            "tls_certificate_verification",
        ),
        (URLError(ssl.SSLError("handshake failed")), "tls_handshake"),
        (TimeoutError("timed out"), "timeout"),
        (
            ConnectionRefusedError(errno.ECONNREFUSED, "refused"),
            "connection_refused",
        ),
        (
            OSError(errno.ENETUNREACH, "network unreachable"),
            "network_unreachable",
        ),
        (OSError("other transport error"), "other_transport_error"),
    ],
)
def test_transport_errors_are_classified_without_raw_messages(error, expected_category):
    assert classify_transport_error(error) == expected_category


def test_database_diagnostic_uses_a_zero_row_probe_and_redacts_configuration(
    monkeypatch,
):
    secret_marker = "service-role-marker"
    monkeypatch.setattr(
        supabase_service.settings, "supabase_url", "https://project.supabase.co"
    )
    monkeypatch.setattr(
        supabase_service.settings, "supabase_service_role_key", secret_marker
    )

    class UnauthorizedProbe:
        def read_rows(self, table, columns, *, filters=None, order=None, limit=None):
            assert table == "prospects"
            assert columns == ("id",)
            assert limit == 0
            raise SupabaseRequestError(
                status_code=401,
                response_body='{"message":"Invalid API key"}',
            )

    monkeypatch.setattr(
        supabase_service,
        "SupabaseRestClient",
        lambda project_url, service_role_key: UnauthorizedProbe(),
    )

    result = supabase_connection_diagnostics()

    assert result["http_status"] == 401
    assert result["response_body"] == '{"message":"Invalid API key"}'
    assert result["tls_verification"] == "enabled"
    assert result["probe"]["limit"] == 0
    assert "project.supabase.co" not in repr(result)
    assert secret_marker not in repr(result)


def test_database_diagnostic_lists_missing_names_only(monkeypatch):
    monkeypatch.setattr(supabase_service.settings, "supabase_url", "")
    monkeypatch.setattr(supabase_service.settings, "supabase_service_role_key", "")

    result = supabase_connection_diagnostics()

    assert result["configured"] is False
    assert result["missing_environment_variables"] == [
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
    ]


def test_schema_probe_reports_unauthorized_without_claiming_tables_are_missing(
    monkeypatch,
):
    client = SupabaseRestClient("https://unit-test.supabase.co", "mock-only")

    def fake_request(method, table, *, query=None, payload=None, extra_headers=None):
        raise SupabaseRequestError(status_code=401)

    monkeypatch.setattr(client, "_request", fake_request)
    result = client.migration_status()

    assert result["connection"] == "unauthorized"
    assert result["schema_status"] == "unverified"
    assert all(migration["status"] == "unauthorized" for migration in result["migrations"])
