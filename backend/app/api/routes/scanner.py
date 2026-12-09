from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.security.auth import OrganizationScope, require_organization
from app.services.supabase import (
    SupabaseConfigurationError,
    SupabaseRequestError,
    get_supabase_client,
)

router = APIRouter(prefix="/v1/scanner", tags=["scanner"])
QUALIFIED_SCORE_THRESHOLD = 60
SCORE_DOLLARS_PER_POINT = Decimal("50")


class ScanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_name: str = Field(min_length=1, max_length=200)
    website: HttpUrl | None = None
    industry: str = Field(min_length=1, max_length=120)
    estimated_missed_calls_per_month: int = Field(ge=0, le=100_000)
    average_customer_job_value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    close_rate: Decimal = Field(ge=0, le=1)
    recovery_rate: Decimal = Field(ge=0, le=1)

    @field_validator("business_name", "industry")
    @classmethod
    def strip_and_require_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank")
        return value


class ScanResult(BaseModel):
    id: str
    business_name: str
    website: str | None
    industry: str
    revenue_recovery_score: int = Field(ge=0, le=100)
    estimated_monthly_revenue_opportunity: Decimal = Field(ge=0)
    assumptions: dict[str, Any]
    created_at: datetime
    stage: Literal["SCANNING", "QUALIFIED"]


def calculate_scan(scan: ScanInput) -> dict[str, Any]:
    opportunity = (
        Decimal(scan.estimated_missed_calls_per_month)
        * scan.average_customer_job_value
        * scan.close_rate
        * scan.recovery_rate
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    score = min(
        100,
        int(
            (opportunity / SCORE_DOLLARS_PER_POINT).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        ),
    )
    stage: Literal["SCANNING", "QUALIFIED"] = (
        "QUALIFIED" if score >= QUALIFIED_SCORE_THRESHOLD else "SCANNING"
    )
    assumptions = {
        "formula": (
            "estimated_monthly_opportunity = missed_calls_per_month "
            "* average_customer_job_value * close_rate * recovery_rate"
        ),
        "estimated_missed_calls_per_month": scan.estimated_missed_calls_per_month,
        "average_customer_job_value": float(scan.average_customer_job_value),
        "close_rate": float(scan.close_rate),
        "recovery_rate": float(scan.recovery_rate),
        "rates_are_fractions_from_0_to_1": True,
        "score_formula": "min(100, round(estimated_monthly_opportunity / 50))",
        "score_dollars_per_point": 50,
        "qualified_score_threshold": QUALIFIED_SCORE_THRESHOLD,
        "revenue_is_estimated_not_recovered": True,
    }
    return {
        "estimated_monthly_revenue_opportunity": opportunity,
        "revenue_recovery_score": score,
        "stage": stage,
        "assumptions": assumptions,
    }


@router.post("/scan", response_model=ScanResult, status_code=201)
def scan_business(
    scan_input: ScanInput,
    organization: OrganizationScope = Depends(require_organization),
) -> ScanResult:
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Supabase configuration is invalid; no prospect was saved.",
        ) from None
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="Supabase is not configured; no prospect was saved.",
        )

    calculated = calculate_scan(scan_input)
    try:
        prospect = client.insert_row(
            "prospects",
            {
                "organization_id": organization.organization_id,
                "business_name": scan_input.business_name,
                "website": str(scan_input.website) if scan_input.website else None,
                "industry": scan_input.industry,
                "stage": calculated["stage"],
                "revenue_recovery_score": calculated["revenue_recovery_score"],
                "estimated_monthly_opportunity": float(
                    calculated["estimated_monthly_revenue_opportunity"]
                ),
                "metadata": {
                    "scanner": "revenue_recovery_v1",
                    "assumptions": calculated["assumptions"],
                },
            },
        )
    except SupabaseRequestError:
        raise HTTPException(
            status_code=503,
            detail="Supabase could not save this scan; no successful scan was recorded.",
        ) from None

    if not prospect.get("id") or not prospect.get("created_at"):
        raise HTTPException(
            status_code=502,
            detail="Supabase saved the scan but returned an incomplete prospect record.",
        )
    return ScanResult(
        id=str(prospect["id"]),
        business_name=scan_input.business_name,
        website=str(scan_input.website) if scan_input.website else None,
        industry=scan_input.industry,
        revenue_recovery_score=calculated["revenue_recovery_score"],
        estimated_monthly_revenue_opportunity=calculated[
            "estimated_monthly_revenue_opportunity"
        ],
        assumptions=calculated["assumptions"],
        created_at=prospect["created_at"],
        stage=calculated["stage"],
    )


class EstimateInput(BaseModel):
    business_name: str
    missed_calls_per_month: int = 0
    average_job_value: float = 0
    lead_close_rate: float = Field(default=0.35, ge=0, le=1)
    recovery_rate: float = Field(default=0.55, ge=0, le=1)
    legitimate_lead_rate: float = Field(default=0.70, ge=0, le=1)


@router.post("/estimate")
def estimate(
    scan_input: EstimateInput,
    _organization: OrganizationScope = Depends(require_organization),
) -> dict[str, Any]:
    legitimate = scan_input.missed_calls_per_month * scan_input.legitimate_lead_rate
    recovered = legitimate * scan_input.recovery_rate
    won = recovered * scan_input.lead_close_rate
    return {
        "business_name": scan_input.business_name,
        "estimated_monthly_revenue_opportunity": round(
            won * scan_input.average_job_value, 2
        ),
        "disclaimer": "Estimate only; verified revenue requires connected operational data.",
    }
