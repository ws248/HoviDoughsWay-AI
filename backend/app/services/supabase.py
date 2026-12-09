import errno
import json
import socket
import ssl
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from app.config import settings


MIGRATION_TABLES: dict[str, tuple[str, ...]] = {
    "001_autopilot_v1.sql": (
        "organizations",
        "prospects",
        "clients",
        "agent_jobs",
        "approvals",
        "activity_logs",
        "revenue_events",
    ),
    "002_workflows_connectors.sql": (
        "workflows",
        "workflow_runs",
        "connector_accounts",
        "connector_events",
    ),
    "003_auth_organization_memberships.sql": ("organization_memberships",),
    "004_inquiry_review.sql": ("inquiries", "business_response_knowledge"),
}

# These columns are copied from the existing SQL migrations. Keeping the
# allow-list here prevents arbitrary table or column names reaching PostgREST.
TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "inquiries": ("id", "organization_id", "submitted_by", "contact_name", "email", "phone", "message", "draft", "knowledge_snapshot", "needs_owner_input", "draft_method", "status", "reviewed_by", "reviewed_at", "created_at"),
    "business_response_knowledge": ("id", "organization_id", "approved_by", "content", "created_at"),
    "organizations": ("id", "name", "created_at"),
    "organization_memberships": (
        "user_id",
        "organization_id",
        "role",
        "status",
        "created_at",
    ),
    "prospects": (
        "id",
        "organization_id",
        "business_name",
        "website",
        "industry",
        "stage",
        "revenue_recovery_score",
        "estimated_monthly_opportunity",
        "metadata",
        "created_at",
    ),
    "clients": (
        "id",
        "organization_id",
        "prospect_id",
        "business_name",
        "status",
        "monthly_fee",
        "service_rules",
        "created_at",
    ),
    "agent_jobs": (
        "id",
        "organization_id",
        "agent_name",
        "action_type",
        "status",
        "priority",
        "run_after",
        "attempts",
        "max_attempts",
        "payload",
        "result",
        "error",
        "created_at",
    ),
    "approvals": (
        "id",
        "organization_id",
        "job_id",
        "action_type",
        "summary",
        "status",
        "created_at",
    ),
    "activity_logs": (
        "id",
        "organization_id",
        "actor_type",
        "actor_name",
        "event_type",
        "message",
        "metadata",
        "created_at",
    ),
    "revenue_events": (
        "id",
        "organization_id",
        "client_id",
        "event_type",
        "amount",
        "attribution_status",
        "metadata",
        "occurred_at",
    ),
    "workflows": (
        "id",
        "organization_id",
        "name",
        "description",
        "version",
        "status",
        "definition",
        "published_at",
        "created_at",
        "updated_at",
    ),
    "workflow_runs": (
        "id",
        "workflow_id",
        "status",
        "input",
        "output",
        "current_node_id",
        "error",
        "started_at",
        "completed_at",
    ),
    "connector_accounts": (
        "id",
        "organization_id",
        "connector_name",
        "status",
        "scopes",
        "secret_reference",
        "metadata",
        "created_at",
    ),
    "connector_events": (
        "id",
        "connector_account_id",
        "workflow_run_id",
        "action",
        "status",
        "request_metadata",
        "response_metadata",
        "created_at",
    ),
}


class SupabaseRequestError(RuntimeError):
    """Database failure with redacted transport classification and provider status."""

    def __init__(
        self,
        status_code: int | None = None,
        response_body: str | None = None,
        failure_category: str | None = None,
    ):
        super().__init__("Supabase request failed")
        self.status_code = status_code
        self.response_body = response_body
        self.failure_category = failure_category


class SupabaseConfigurationError(ValueError):
    pass


def validate_supabase_url(project_url: str) -> str | None:
    """Return a safe format error code, never the supplied URL."""
    if not project_url or any(character.isspace() for character in project_url):
        return "invalid_url_format"
    try:
        parsed = urlsplit(project_url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return "invalid_url_format"

    if not hostname:
        return "missing_hostname"
    if parsed.username is not None or parsed.password is not None:
        return "embedded_credentials_not_allowed"
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and hostname.lower() in {"localhost", "127.0.0.1"}
    ):
        return "https_required"
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        return "project_origin_only"
    if port is not None and not 1 <= port <= 65535:
        return "invalid_port"
    return None


def classify_transport_error(error: BaseException) -> str:
    cause = error.reason if isinstance(error, URLError) else error

    if isinstance(cause, socket.gaierror):
        return "dns_resolution"
    if isinstance(cause, ssl.SSLCertVerificationError):
        return "tls_certificate_verification"
    if isinstance(cause, ssl.SSLError):
        return "tls_handshake"
    if isinstance(cause, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(cause, ConnectionRefusedError):
        return "connection_refused"
    if isinstance(cause, ConnectionResetError):
        return "connection_reset"
    if isinstance(cause, ConnectionAbortedError):
        return "connection_aborted"
    if isinstance(cause, OSError):
        errno_categories = {
            errno.ECONNREFUSED: "connection_refused",
            errno.ECONNRESET: "connection_reset",
            errno.ECONNABORTED: "connection_aborted",
            errno.EHOSTUNREACH: "host_unreachable",
            errno.ENETUNREACH: "network_unreachable",
            errno.ETIMEDOUT: "timeout",
        }
        return errno_categories.get(cause.errno, "other_transport_error")
    return "other_transport_error"


class SupabaseRestClient:
    def __init__(
        self,
        project_url: str,
        service_role_key: str,
        timeout_seconds: float = 5,
    ) -> None:
        self.project_url = project_url.rstrip("/")
        self.service_role_key = service_role_key
        self.timeout_seconds = timeout_seconds

    def _request(
        self,
        method: str,
        table: str,
        *,
        query: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[Any, dict[str, str]]:
        if table not in TABLE_COLUMNS:
            raise ValueError("Unknown Supabase table")

        query_string = urlencode(query or {})
        url = f"{self.project_url}/rest/v1/{table}"
        if query_string:
            url = f"{url}?{query_string}"

        headers = {
            "apikey": self.service_role_key,
            "Accept": "application/json",
        }
        # Modern Supabase secret keys (sb_secret_...) are API keys, not JWTs.
        # Legacy service-role keys are JWTs and still need the Bearer header.
        if not self.service_role_key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {self.service_role_key}"
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)

        body = json.dumps(payload, separators=(",", ":")).encode() if payload is not None else None
        request = Request(url, data=body, headers=headers, method=method)
        try:
            with urlopen(
                request,
                timeout=self.timeout_seconds,
                context=ssl.create_default_context(),
            ) as response:
                response_body = response.read()
                response_headers = {
                    key.lower(): value for key, value in response.headers.items()
                }
        except HTTPError as error:
            error_body = error.read().decode("utf-8", errors="replace")
            raise SupabaseRequestError(
                status_code=error.code,
                response_body=error_body,
            ) from None
        except UnicodeEncodeError:
            raise SupabaseRequestError(
                failure_category="invalid_header_encoding"
            ) from None
        except (URLError, TimeoutError, OSError) as error:
            raise SupabaseRequestError(
                failure_category=classify_transport_error(error)
            ) from None

        if not response_body:
            return None, response_headers
        try:
            return json.loads(response_body), response_headers
        except json.JSONDecodeError:
            raise SupabaseRequestError(
                failure_category="invalid_json_response"
            ) from None

    def read_rows(
        self,
        table: str,
        columns: tuple[str, ...],
        *,
        filters: dict[str, str] | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        if table not in TABLE_COLUMNS:
            raise ValueError("Unknown Supabase table")
        if not columns or any(column not in TABLE_COLUMNS[table] for column in columns):
            raise ValueError("Unknown Supabase column")
        filters = filters or {}
        if any(column not in TABLE_COLUMNS[table] for column in filters):
            raise ValueError("Unknown Supabase filter column")
        if order:
            order_parts = order.split(".")
            if (
                len(order_parts) != 2
                or order_parts[0] not in TABLE_COLUMNS[table]
                or order_parts[1] not in {"asc", "desc"}
            ):
                raise ValueError("Invalid Supabase order")
        if limit is not None and limit < 0:
            raise ValueError("Invalid Supabase limit")

        if limit == 0:
            query = {
                "select": ",".join(columns),
                **filters,
                "limit": "0",
            }
            if order:
                query["order"] = order
            result, _ = self._request("GET", table, query=query)
            if not isinstance(result, list):
                raise SupabaseRequestError(
                    failure_category="unexpected_response_shape"
                )
            return []

        page_size = min(limit, 500) if limit is not None else 500
        rows: list[dict[str, Any]] = []
        offset = 0

        while True:
            current_limit = page_size
            if limit is not None:
                current_limit = min(page_size, limit - offset)
                if current_limit <= 0:
                    break
            query = {
                "select": ",".join(columns),
                **filters,
                "limit": str(current_limit),
            }
            if order:
                query["order"] = order
            range_end = offset + current_limit - 1
            result, _ = self._request(
                "GET",
                table,
                query=query,
                extra_headers={"Range": f"{offset}-{range_end}"},
            )
            if not isinstance(result, list):
                raise SupabaseRequestError(
                    failure_category="unexpected_response_shape"
                )
            rows.extend(row for row in result if isinstance(row, dict))

            if limit is not None or len(result) < current_limit:
                break
            offset += len(result)
            if offset > 10_000_000:
                raise SupabaseRequestError()
        return rows

    def insert_row(self, table: str, payload: dict[str, Any]) -> dict[str, Any]:
        if table not in TABLE_COLUMNS:
            raise ValueError("Unknown Supabase table")
        if not payload or any(column not in TABLE_COLUMNS[table] for column in payload):
            raise ValueError("Unknown or empty Supabase insert")
        result, _ = self._request(
            "POST",
            table,
            payload=payload,
            extra_headers={"Prefer": "return=representation"},
        )
        if not isinstance(result, list) or not result or not isinstance(result[0], dict):
            raise SupabaseRequestError()
        return result[0]

    def decide_inquiry(self, inquiry_id: str, organization_id: str, user_id: str, status: str):
        if status not in {"APPROVED", "REJECTED"}:
            raise ValueError("Invalid inquiry decision")
        result, _ = self._request("PATCH", "inquiries", query={
            "id": f"eq.{inquiry_id}", "organization_id": f"eq.{organization_id}", "status": "eq.PENDING",
        }, payload={"status": status, "reviewed_by": user_id},
            extra_headers={"Prefer": "return=representation"})
        if not isinstance(result, list):
            raise SupabaseRequestError()
        return result[0] if result else None

    def migration_status(self) -> dict[str, Any]:
        table_status: dict[str, str] = {}
        for table, columns in TABLE_COLUMNS.items():
            try:
                self.read_rows(table, columns, limit=0)
                table_status[table] = "present"
            except SupabaseRequestError as error:
                if error.status_code in {400, 404}:
                    table_status[table] = "missing"
                elif error.status_code in {401, 403}:
                    table_status[table] = "unauthorized"
                else:
                    table_status[table] = "unavailable"

        migrations = []
        for filename, tables in MIGRATION_TABLES.items():
            states = [table_status[table] for table in tables]
            if all(state == "present" for state in states):
                state = "schema_present"
            elif "missing" in states:
                state = "missing_objects"
            elif "unauthorized" in states:
                state = "unauthorized"
            else:
                state = "unavailable"
            migrations.append(
                {
                    "file": filename,
                    "status": state,
                    "tables": {table: table_status[table] for table in tables},
                }
            )

        return {
            "configured": True,
            "connection": (
                "unauthorized"
                if "unauthorized" in table_status.values()
                else "reachable"
                if any(state != "unavailable" for state in table_status.values())
                else "unavailable"
            ),
            "schema_status": (
                "ready"
                if all(state == "present" for state in table_status.values())
                else "incomplete"
                if "missing" in table_status.values()
                else "unverified"
            ),
            "verification": "PostgREST table-and-column probe; not migration history",
            "migrations": migrations,
        }


def get_supabase_client() -> SupabaseRestClient | None:
    project_url = (settings.supabase_url or "").strip()
    service_role_key = (settings.supabase_service_role_key or "").strip()
    if not project_url or not service_role_key:
        return None
    format_error = validate_supabase_url(project_url)
    if format_error:
        raise SupabaseConfigurationError(format_error)
    return SupabaseRestClient(project_url, service_role_key)


def supabase_connection_diagnostics() -> dict[str, Any]:
    project_url = (settings.supabase_url or "").strip()
    service_role_key = (settings.supabase_service_role_key or "").strip()
    missing_variables = [
        name
        for name, value in (
            ("SUPABASE_URL", project_url),
            ("SUPABASE_SERVICE_ROLE_KEY", service_role_key),
        )
        if not value
    ]
    if missing_variables:
        return {
            "configured": False,
            "url_format": "not_checked" if not project_url else "valid",
            "missing_environment_variables": missing_variables,
        }

    format_error = validate_supabase_url(project_url)
    if format_error:
        return {
            "configured": True,
            "url_format": "invalid",
            "url_format_error": format_error,
            "tls_verification": "not_started",
        }

    parsed_url = urlsplit(project_url)
    tls_verification = (
        "enabled" if parsed_url.scheme == "https" else "not_applicable_local_http"
    )
    client = SupabaseRestClient(project_url, service_role_key)
    probe = {
        "method": "GET",
        "path": "/rest/v1/prospects",
        "select": "id",
        "limit": 0,
    }
    try:
        client.read_rows("prospects", ("id",), limit=0)
    except SupabaseRequestError as error:
        return {
            "configured": True,
            "url_format": "valid",
            "tls_verification": tls_verification,
            "probe": probe,
            "result": (
                "request_error"
                if error.failure_category == "invalid_header_encoding"
                else "transport_error"
                if error.status_code is None
                else "http_error"
            ),
            "http_status": error.status_code,
            "transport_error": error.failure_category,
            "response_body": error.response_body,
        }

    return {
        "configured": True,
        "url_format": "valid",
        "tls_verification": tls_verification,
        "probe": probe,
        "result": "success",
        "http_status": 200,
        "transport_error": None,
        "response_body": None,
    }


def unconfigured_migration_status() -> dict[str, Any]:
    return {
        "configured": False,
        "connection": "not_configured",
        "schema_status": "unverified",
        "verification": "Supabase credentials are not configured; no remote schema was queried",
        "required_environment_variables": [
            "SUPABASE_URL",
            "SUPABASE_SERVICE_ROLE_KEY",
        ],
        "migrations": [
            {
                "file": filename,
                "status": "unverified",
                "tables": {table: "unverified" for table in tables},
            }
            for filename, tables in MIGRATION_TABLES.items()
        ],
    }
