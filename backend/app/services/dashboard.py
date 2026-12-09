from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from app.services.supabase import SupabaseRestClient


DEMO_DASHBOARD: dict[str, Any] = {
    "mode": "supervised",
    "data_source": "demo",
    "system_health": 98,
    "agents_working": 11,
    "approvals_needed": 3,
    "metrics": {
        "scanned": 247,
        "qualified": 53,
        "clients": 12,
        "revenue": 86430,
        "mrr": 18000,
    },
    "pipeline": {
        "scanning": 41,
        "qualified": 53,
        "outreach": 32,
        "engaged": 18,
        "demo": 7,
        "proposal": 4,
        "onboarding": 3,
        "live": 12,
        "retention": 12,
    },
    "activity": [
        {
            "time": "09:01",
            "message": "Prospecting Agent scanned 22 roofing companies.",
            "status": "complete",
        },
        {
            "time": "09:08",
            "message": "6 businesses passed qualification.",
            "status": "complete",
        },
        {
            "time": "09:15",
            "message": "Outreach Agent launched 6 personalized sequences.",
            "status": "complete",
        },
        {
            "time": "09:46",
            "message": "A business owner replied.",
            "status": "engaged",
        },
        {
            "time": "10:06",
            "message": "Demo Agent created a receptionist demo.",
            "status": "complete",
        },
        {
            "time": "10:30",
            "message": "Proposal needs owner approval.",
            "status": "approval",
        },
    ],
}


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        return Decimal(0)


def _whole_currency(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _activity_time(value: Any) -> str:
    if not isinstance(value, str):
        return "--:--"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.strftime("%H:%M")
    except ValueError:
        return "--:--"


def dashboard_from_supabase(
    client: SupabaseRestClient,
    organization_id: str,
) -> dict[str, Any]:
    organization_filter = {"organization_id": f"eq.{organization_id}"}
    prospects = client.read_rows("prospects", ("stage",), filters=organization_filter)
    clients = client.read_rows(
        "clients", ("status", "monthly_fee"), filters=organization_filter
    )
    jobs = client.read_rows("agent_jobs", ("status",), filters=organization_filter)
    approvals = client.read_rows(
        "approvals", ("status",), filters=organization_filter
    )
    inquiry_reviews = client.read_rows(
        "inquiries", ("status",), filters=organization_filter
    )
    confirmed_revenue = client.read_rows(
        "revenue_events",
        ("amount", "attribution_status"),
        filters={
            **organization_filter,
            "attribution_status": "eq.CONFIRMED",
        },
    )
    recent_activity = client.read_rows(
        "activity_logs",
        ("actor_name", "event_type", "message", "created_at"),
        filters=organization_filter,
        order="created_at.desc",
        limit=6,
    )

    prospect_stages = Counter(str(row.get("stage") or "").upper() for row in prospects)
    client_statuses = Counter(str(row.get("status") or "").upper() for row in clients)
    job_statuses = Counter(str(row.get("status") or "").upper() for row in jobs)
    approval_statuses = Counter(str(row.get("status") or "").upper() for row in approvals)

    failed_jobs = sum(
        count for state, count in job_statuses.items() if state in {"FAILED", "ERROR"}
    )
    system_health = (
        round(100 * (len(jobs) - failed_jobs) / len(jobs)) if jobs else 100
    )

    activity = []
    for row in recent_activity:
        event_type = str(row.get("event_type") or "").upper()
        if "APPROVAL" in event_type or "PENDING" in event_type:
            state = "approval"
        elif "ENGAGED" in event_type or "REPLY" in event_type:
            state = "engaged"
        else:
            state = "complete"
        activity.append(
            {
                "time": _activity_time(row.get("created_at")),
                "message": str(row.get("message") or row.get("actor_name") or "Activity recorded."),
                "status": state,
            }
        )

    return {
        "mode": "supervised",
        "data_source": "supabase",
        "system_health": system_health,
        "agents_working": job_statuses["RUNNING"],
        "approvals_needed": approval_statuses["PENDING"] + sum(row.get("status") == "PENDING" for row in inquiry_reviews),
        "metrics": {
            "scanned": len(prospects),
            "qualified": prospect_stages["QUALIFIED"],
            "clients": client_statuses["LIVE"],
            "revenue": _whole_currency(
                sum(
                    (_decimal(row.get("amount")) for row in confirmed_revenue),
                    Decimal(0),
                )
            ),
            "mrr": _whole_currency(
                sum(
                    (
                        _decimal(row.get("monthly_fee"))
                        for row in clients
                        if str(row.get("status") or "").upper() == "LIVE"
                    ),
                    Decimal(0),
                )
            ),
        },
        "pipeline": {
            "scanning": prospect_stages["SCANNING"],
            "qualified": prospect_stages["QUALIFIED"],
            "outreach": prospect_stages["OUTREACH"],
            "engaged": prospect_stages["ENGAGED"],
            "demo": prospect_stages["DEMO"],
            "proposal": prospect_stages["PROPOSAL"],
            "onboarding": client_statuses["ONBOARDING"],
            "live": client_statuses["LIVE"],
            "retention": client_statuses["RETENTION"],
        },
        "activity": activity,
    }
