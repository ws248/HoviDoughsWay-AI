"use client";

import InquiryDesk from "./inquiry-desk";

import {useCallback, useEffect, useState} from "react";
import {useAuthorizedFetch} from "./auth-provider";
import {appApiPath, appBasePath} from "../lib/app-path";

type Approval = {
  id: string;
  action_type: string;
  summary: string;
  status: string;
  created_at: string;
};

type ApprovalResponse = {
  data_source: "supabase";
  approvals: Approval[];
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isApprovalResponse(value: unknown): value is ApprovalResponse {
  return isRecord(value)
    && value.data_source === "supabase"
    && Array.isArray(value.approvals)
    && value.approvals.every((item: unknown) =>
      isRecord(item)
      && typeof item.id === "string"
      && typeof item.action_type === "string"
      && typeof item.summary === "string"
      && typeof item.status === "string"
      && typeof item.created_at === "string"
    );
}

function responseError(value: unknown) {
  if (isRecord(value) && typeof value.detail === "string") return value.detail;
  return "The approval list could not be loaded. Please try again.";
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export default function ApprovalCenterClient() {
  const authorizedFetch = useAuthorizedFetch();
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  const loadApprovals = useCallback(async (signal: AbortSignal) => {
    setLoading(true);
    setError("");
    setApprovals([]);
    try {
      const response = await authorizedFetch(appApiPath("approvals"), {
        signal,
      });
      const payload: unknown = await response.json().catch(() => null);
      if (!response.ok) throw new Error(responseError(payload));
      if (!isApprovalResponse(payload)) {
        throw new Error("The approval service returned an invalid response.");
      }
      setApprovals(payload.approvals);
    } catch (caught) {
      if (signal.aborted) return;
      setApprovals([]);
      setError(caught instanceof Error
        ? caught.message
        : "The approval list could not be loaded. Please try again.");
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, [authorizedFetch]);

  useEffect(() => {
    const controller = new AbortController();
    void loadApprovals(controller.signal);
    return () => controller.abort();
  }, [attempt, loadApprovals]);

  return (
    <main className="shell">
      <header className="approval-header">
        <a className="back-link" href={appBasePath() || "/"}>← Dashboard</a>
        <div className="header-controls">
          <span className={`data-indicator ${loading || error ? "fallback" : "connected"}`}>
            DATA: {loading ? "CONNECTING" : error ? "UNAVAILABLE" : "SUPABASE"}
          </span>
          <span className="badge">OWNER REVIEW</span>
        </div>
      </header>

      <InquiryDesk />

      <section className="card full approval-card" aria-labelledby="approval-title">
        <h1 id="approval-title">Approval Center</h1>
        <p className="muted">
          Legacy automation requests from Supabase are read-only below. Review inquiry drafts in the desk above.
        </p>

        {loading && (
          <p className="approval-state" role="status" aria-live="polite">
            Loading approval requests…
          </p>
        )}

        {!loading && error && (
          <div className="approval-state approval-error" role="alert">
            <p>{error}</p>
            <button className="cta retry-button" type="button" onClick={() => setAttempt((count) => count + 1)}>
              Try again
            </button>
          </div>
        )}

        {!loading && !error && approvals.length === 0 && (
          <p className="approval-state" role="status">
            No approval requests found.
          </p>
        )}

        {!loading && !error && approvals.length > 0 && (
          <ul className="approval-list" aria-label="Approval requests">
            {approvals.map((approval) => (
              <li className="approval-item" key={approval.id}>
                <div className="approval-item-heading">
                  <strong>{approval.action_type.replaceAll("_", " ")}</strong>
                  <span className={`approval-status ${approval.status.toLowerCase()}`}>
                    {approval.status}
                  </span>
                </div>
                <p>{approval.summary}</p>
                <time dateTime={approval.created_at}>{formatDate(approval.created_at)}</time>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
