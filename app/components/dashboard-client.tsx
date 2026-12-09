"use client";

import {FormEvent, useCallback, useEffect, useState} from "react";
import {useAuthorizedFetch} from "./auth-provider";
import {appApiPath, appBasePath} from "../lib/app-path";
import {DashboardData, isDashboardData} from "../lib/dashboard";

type ScanResult = {
  id: string;
  business_name: string;
  website: string | null;
  industry: string;
  revenue_recovery_score: number;
  estimated_monthly_revenue_opportunity: number | string;
  assumptions: Record<string, unknown>;
  created_at: string;
  stage: "SCANNING" | "QUALIFIED";
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isScanResult(value: unknown): value is ScanResult {
  return isRecord(value)
    && typeof value.id === "string"
    && typeof value.business_name === "string"
    && typeof value.industry === "string"
    && typeof value.revenue_recovery_score === "number"
    && (typeof value.estimated_monthly_revenue_opportunity === "number"
      || typeof value.estimated_monthly_revenue_opportunity === "string")
    && isRecord(value.assumptions)
    && typeof value.created_at === "string"
    && (value.stage === "SCANNING" || value.stage === "QUALIFIED");
}

function errorMessage(value: unknown, fallback = "The request could not be completed.") {
  if (isRecord(value) && typeof value.detail === "string") return value.detail;
  if (isRecord(value) && Array.isArray(value.detail)) {
    return "Some scan fields are invalid. Review the values and try again.";
  }
  return fallback;
}

const usd = (amount: number) => new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
}).format(amount);

export default function DashboardClient() {
  const authorizedFetch = useAuthorizedFetch();
  const [data, setData] = useState<DashboardData | null>(null);
  const [backendConnected, setBackendConnected] = useState(false);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [dashboardError, setDashboardError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [scanError, setScanError] = useState("");
  const [scanNotice, setScanNotice] = useState("");
  const [scanResult, setScanResult] = useState<ScanResult | null>(null);

  const refreshDashboard = useCallback(async (): Promise<boolean> => {
    setDashboardLoading(true);
    setDashboardError("");
    try {
      const response = await authorizedFetch(appApiPath("autopilot/status"), {
        signal: AbortSignal.timeout(7000),
      });
      const payload: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(errorMessage(payload, "Dashboard data could not be loaded."));
      }
      if (!isDashboardData(payload)) throw new Error("Invalid dashboard response");
      setData(payload);
      setBackendConnected(true);
      return true;
    } catch (error) {
      setData(null);
      setBackendConnected(false);
      setDashboardError(
        error instanceof Error ? error.message : "Dashboard data could not be loaded.",
      );
      return false;
    } finally {
      setDashboardLoading(false);
    }
  }, [authorizedFetch]);

  useEffect(() => {
    void refreshDashboard();
    const timer = window.setInterval(() => {
      void refreshDashboard();
    }, 30_000);
    return () => window.clearInterval(timer);
  }, [refreshDashboard]);

  async function handleScan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submittedForm = event.currentTarget;
    setSubmitting(true);
    setScanError("");
    setScanNotice("");
    setScanResult(null);

    const form = new FormData(submittedForm);
    const body = {
      business_name: String(form.get("business_name") ?? "").trim(),
      website: String(form.get("website") ?? "").trim() || null,
      industry: String(form.get("industry") ?? "").trim(),
      estimated_missed_calls_per_month: Number(form.get("missed_calls")),
      average_customer_job_value: Number(form.get("average_job_value")),
      close_rate: Number(form.get("close_rate")) / 100,
      recovery_rate: Number(form.get("recovery_rate")) / 100,
    };

    try {
      const response = await authorizedFetch(appApiPath("scanner/scan"), {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(12_000),
      });
      const result: unknown = await response.json().catch(() => null);
      if (!response.ok) throw new Error(errorMessage(result, "The scan could not be completed."));
      if (!isScanResult(result)) throw new Error("The scanner returned an invalid response.");

      setScanResult(result);
      submittedForm.reset();
      const refreshed = await refreshDashboard();
      setScanNotice(refreshed
        ? `Saved to Supabase as ${result.stage}; dashboard counts refreshed.`
        : `Saved to Supabase as ${result.stage}; dashboard refresh failed.`);
    } catch (error) {
      setScanError(error instanceof Error ? error.message : "The scan could not be completed.");
    } finally {
      setSubmitting(false);
    }
  }

  const dataIsSupabase = data?.data_source === "supabase";
  return (
    <main className="shell">
      <header className="header">
        <div>
          <h1>HoviDoughsWay AI Revenue System</h1>
          <div className="sub">Autopilot Control Center — Find. Prove. Convert. Recover. Scale.</div>
        </div>
        <div className="header-controls">
          <span className={`backend-indicator ${backendConnected ? "connected" : "fallback"}`} role="status" aria-live="polite">
            <span className="backend-indicator-dot" aria-hidden="true" />
            BACKEND: {backendConnected ? "CONNECTED" : dashboardLoading ? "CHECKING" : "UNAVAILABLE"}
          </span>
          <span className={`data-indicator ${dataIsSupabase ? "connected" : "fallback"}`} role="status">
            DATA: {dataIsSupabase ? "SUPABASE" : dashboardLoading ? "CHECKING" : "UNAVAILABLE"}
          </span>
          <div className="badge">AUTOPILOT: {(data?.mode ?? "supervised").toUpperCase()}</div>
        </div>
      </header>

      <section className="grid">
        <p className={`data-source-note ${dataIsSupabase ? "live" : "unavailable"}`} role={dashboardError ? "alert" : "status"}>
          {dataIsSupabase
            ? "LIVE SUPABASE DATA — Metrics and pipeline counts are calculated from database records; activity entries come from Supabase activity logs."
            : dashboardError
              ? `ORGANIZATION DATA UNAVAILABLE — ${dashboardError}`
              : "Loading authorized organization data…"}
        </p>
        <div className="card full scanner-card">
          <h2>Revenue Recovery Scanner</h2>
          <p className="muted">
            Enter one business to estimate missed-call revenue opportunity. An estimate is not recovered revenue.
          </p>
          <form className="scanner-form" onSubmit={handleScan}>
            <label className="scanner-field">
              Business name
              <input name="business_name" required maxLength={200} autoComplete="organization" />
            </label>
            <label className="scanner-field">
              Website <span className="muted">(optional)</span>
              <input name="website" type="url" placeholder="https://example.com" />
            </label>
            <label className="scanner-field">
              Industry
              <input name="industry" required maxLength={120} placeholder="Roofing" />
            </label>
            <label className="scanner-field">
              Estimated missed calls / month
              <input name="missed_calls" type="number" min="0" max="100000" step="1" defaultValue="25" required />
            </label>
            <label className="scanner-field">
              Average customer / job value ($)
              <input name="average_job_value" type="number" min="0.01" step="0.01" defaultValue="800" required />
            </label>
            <label className="scanner-field">
              Close rate (%)
              <input name="close_rate" type="number" min="0" max="100" step="0.1" defaultValue="35" required />
            </label>
            <label className="scanner-field">
              Recovery rate (%)
              <input name="recovery_rate" type="number" min="0" max="100" step="0.1" defaultValue="55" required />
            </label>
            <div className="scanner-submit">
              <button className="cta scan-button" type="submit" disabled={submitting}>
                {submitting ? "Saving scan…" : "Run test scan"}
              </button>
            </div>
          </form>
          {scanError && <p className="scan-message error" role="alert">{scanError}</p>}
          {scanNotice && <p className="scan-message success" role="status">{scanNotice}</p>}
          {scanResult && (
            <div className="scan-result" role="status">
              <strong>{scanResult.business_name}</strong>
              <span>Score: {scanResult.revenue_recovery_score}/100</span>
              <span>Monthly opportunity: {usd(Number(scanResult.estimated_monthly_revenue_opportunity))}</span>
              <span>Stage: {scanResult.stage}</span>
              <span>Saved: {new Date(scanResult.created_at).toLocaleString()}</span>
            </div>
          )}
        </div>

        {data && <>
        <div className="card metric"><div className="label">Businesses Scanned</div><div className="value">{data.metrics.scanned}</div></div>
        <div className="card metric"><div className="label">Qualified Prospects</div><div className="value">{data.metrics.qualified}</div></div>
        <div className="card metric"><div className="label">Live Clients</div><div className="value">{data.metrics.clients}</div></div>
        <div className="card metric"><div className="label">Revenue Recovered</div><div className="value">{usd(data.metrics.revenue)}</div></div>
        <div className="card wide">
          <h2>Autonomous Pipeline</h2>
          <div className="pipeline">
            {Object.entries(data.pipeline).map(([stage, count]) => (
              <div className="stage" key={stage}>
                <strong>{stage.toUpperCase()}</strong>
                <span>{count} records</span>
              </div>
            ))}
          </div>
        </div>
        <aside className="card side">
          <h2>Control Policy</h2>
          <p>System health: <b>{data.system_health}%</b></p>
          <p>Agents working: <b>{data.agents_working}</b></p>
          <p>Approvals needed: <b>{data.approvals_needed}</b></p>
          <p>MRR: <b>{usd(data.metrics.mrr)}</b></p>
          <a className="cta approval-link" href={`${appBasePath()}/approvals`}>
            Open Approval Center
          </a>
        </aside>
        <div className="card full">
          <h2>Agent Activity Feed</h2>
          {data.activity.length === 0
            ? <p className="muted">No activity recorded yet.</p>
            : data.activity.map((activity, index) => (
              <div className="activity" key={`${activity.time}-${index}`}>
                <span>{activity.time}</span>
                <span>{activity.message}</span>
                <span className="pill">{activity.status}</span>
              </div>
            ))}
        </div>
        </>}
      </section>
    </main>
  );
}
