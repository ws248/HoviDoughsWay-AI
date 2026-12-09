"""Authenticated, draft-only inquiry workflow. No outbound connectors are invoked."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.security.auth import OrganizationScope, require_organization
from app.config import settings
from app.services.inquiry_drafting import create_draft
from app.services.supabase import (
    TABLE_COLUMNS, SupabaseConfigurationError, SupabaseRequestError, get_supabase_client,
)

router = APIRouter(prefix="/v1/inquiries", tags=["inquiries"])


class InquiryInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contact_name: str = Field(min_length=1, max_length=160)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=50)
    message: str = Field(min_length=1, max_length=5000)

    @model_validator(mode="after")
    def contact_required(self):
        if not self.email and not self.phone:
            raise ValueError("Enter an email or phone number.")
        if self.email and ("@" not in self.email or any(c.isspace() for c in self.email)):
            raise ValueError("Enter a valid email address.")
        return self


class KnowledgeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    content: str = Field(max_length=8000)


class DecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["APPROVED", "REJECTED"]


def database():
    try:
        client = get_supabase_client()
    except SupabaseConfigurationError:
        client = None
    if client is None:
        raise HTTPException(503, "Supabase is not configured.")
    return client


def unavailable():
    return HTTPException(503, "Inquiry storage is unavailable. Check migrations 004/005 and database access.")


def owner(scope: OrganizationScope):
    if scope.role != "owner":
        raise HTTPException(403, "Only the business owner may perform this action.")


def latest_knowledge(client, organization_id):
    rows = client.read_rows("business_response_knowledge", TABLE_COLUMNS["business_response_knowledge"],
        filters={"organization_id": f"eq.{organization_id}"}, order="created_at.desc", limit=1)
    return rows[0]["content"] if rows else ""


@router.get("")
def list_inquiries(scope: OrganizationScope = Depends(require_organization)):
    try:
        rows = database().read_rows("inquiries", TABLE_COLUMNS["inquiries"],
            filters={"organization_id": f"eq.{scope.organization_id}"}, order="created_at.desc", limit=100)
        return {"inquiries": rows, "can_review": scope.role == "owner", "data_source": "supabase",
                "ai_drafting_enabled": settings.ai_drafting_enabled}
    except SupabaseRequestError:
        raise unavailable() from None


@router.post("", status_code=201)
def create_inquiry(body: InquiryInput, scope: OrganizationScope = Depends(require_organization)):
    client = database()
    try:
        knowledge = latest_knowledge(client, scope.organization_id)
        result = create_draft(body.contact_name, body.message, knowledge, scope.organization_id)
        row = client.insert_row("inquiries", {
            **body.model_dump(), "organization_id": scope.organization_id,
            "submitted_by": scope.user_id, "draft": result.text,
            "knowledge_snapshot": knowledge, "needs_owner_input": result.needs_owner_input,
            "draft_method": result.method, "status": "PENDING",
        })
        return {"inquiry": row, "drafting_notice": result.notice}
    except SupabaseRequestError:
        raise unavailable() from None


@router.get("/knowledge")
def get_knowledge(scope: OrganizationScope = Depends(require_organization)):
    try:
        return {"content": latest_knowledge(database(), scope.organization_id), "can_edit": scope.role == "owner"}
    except SupabaseRequestError:
        raise unavailable() from None


@router.post("/knowledge", status_code=201)
def save_knowledge(body: KnowledgeInput, scope: OrganizationScope = Depends(require_organization)):
    owner(scope)
    try:
        database().insert_row("business_response_knowledge", {
            "organization_id": scope.organization_id, "approved_by": scope.user_id, "content": body.content,
        })
        return {"content": body.content}
    except SupabaseRequestError:
        raise unavailable() from None


@router.patch("/{inquiry_id}")
def decide(inquiry_id: UUID, body: DecisionInput, scope: OrganizationScope = Depends(require_organization)):
    owner(scope)
    client = database()
    try:
        rows = client.read_rows("inquiries", TABLE_COLUMNS["inquiries"], filters={
            "id": f"eq.{inquiry_id}", "organization_id": f"eq.{scope.organization_id}"}, limit=1)
        if not rows:
            raise HTTPException(404, "Inquiry not found.")
        if rows[0]["status"] != "PENDING":
            raise HTTPException(409, "This inquiry has already been reviewed.")
        if body.status == "APPROVED" and rows[0]["needs_owner_input"]:
            raise HTTPException(409, "This draft needs owner input. Reject it, update approved information or resolve AI availability, and submit a new inquiry.")
        row = client.decide_inquiry(str(inquiry_id), scope.organization_id, scope.user_id, body.status)
        if row is None:
            raise HTTPException(409, "This inquiry has already been reviewed. Refresh the list.")
        return {"inquiry": row}
    except SupabaseRequestError:
        raise unavailable() from None
