"use client";
import {FormEvent, useEffect, useState} from "react";
import {useAuthorizedFetch} from "./auth-provider";
import {appApiPath} from "../lib/app-path";

type Inquiry = {
  id: string; contact_name: string; email: string; phone: string; message: string;
  draft: string; status: "PENDING" | "APPROVED" | "REJECTED";
  needs_owner_input: boolean; created_at: string;
  draft_method?: "template" | "ai_grounded";
};
export default function InquiryDesk() {
  const fetchAuthorized = useAuthorizedFetch();
  const [rows, setRows] = useState<Inquiry[]>([]);
  const [knowledge, setKnowledge] = useState("");
  const [canReview, setCanReview] = useState(false);
  const [aiEnabled, setAiEnabled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [fields, setFields] = useState({contact_name: "", email: "", phone: "", message: ""});
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setRows([]); setKnowledge(""); setCanReview(false); setAiEnabled(false); setError(""); setNotice("");
    const get = async (path: string) => {
      const response = await fetchAuthorized(appApiPath(path), {signal: controller.signal});
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Unable to load inquiry data.");
      return data;
    };
    void Promise.all([get("inquiries"), get("inquiries/knowledge")]).then(([list, info]) => {
      if (controller.signal.aborted) return;
      if (!Array.isArray(list.inquiries) || typeof info.content !== "string") throw new Error("Invalid inquiry response.");
      setRows(list.inquiries); setKnowledge(info.content); setCanReview(list.can_review === true);
      setAiEnabled(list.ai_drafting_enabled === true);
    }).catch((e) => {if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "Unable to load inquiries.");})
      .finally(() => {if (!controller.signal.aborted) setLoading(false);});
    return () => controller.abort();
  }, [fetchAuthorized, attempt]);

  async function mutate(path: string, method: string, body: unknown) {
    const response = await fetchAuthorized(appApiPath(path), {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check the form and try again.");
    return data;
  }
  async function run(action: () => Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try {await action();} catch (e) {setError(e instanceof Error ? e.message : "Action failed.");}
    finally {setBusy(false);}
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const data = await mutate("inquiries", "POST", fields);
      setRows(current => [data.inquiry, ...current].slice(0, 100));
      setFields({contact_name: "", email: "", phone: "", message: ""});
      setNotice(data.drafting_notice || "Inquiry and draft saved. Nothing was sent.");
    });
  }
  return <section className="card full inquiry-desk" id="inquiry-desk" aria-labelledby="inquiry-title">
    <h2 id="inquiry-title">Inquiry & response desk</h2>
    <p className="muted">Capture an inquiry, review its draft, and record an owner decision. Approval saves a decision only. Messages, bookings, and payments are not sent or created.</p>
    <p className="badge">{aiEnabled ? "AI-ASSISTED DRAFTS" : "TEMPLATE DRAFTS"} · OWNER REVIEW</p>
    {loading && <p role="status">Loading inquiries…</p>}
    {error && <div role="alert"><p>{error}</p><button type="button" disabled={busy || loading} onClick={() => setAttempt(a => a + 1)}>Reload</button></div>}
    {notice && <p role="status">{notice}</p>}
    {!loading && <>
      {canReview && <form onSubmit={event => {event.preventDefault(); void run(async () => {
        await mutate("inquiries/knowledge", "POST", {content: knowledge});
        setNotice("Approved information saved for new inquiries. Existing drafts keep their original information.");
      });}}>
        <label htmlFor="approved-information">Owner-approved business information</label>
        <p className="muted">Enter verified services, hours, prices, and contact details. Put each topic with its conditions on a separate line. New drafts use this information; existing drafts keep their original information. Do not include passwords or private notes. When AI is enabled, this information and the inquiry message are processed by OpenAI.</p>
        <textarea id="approved-information" rows={5} maxLength={8000} value={knowledge} onChange={e => setKnowledge(e.target.value)} disabled={busy} />
        <button className="cta" disabled={busy} type="submit">Save approved information</button>
      </form>}
      <form onSubmit={submit}>
        <h3>Enter an inquiry</h3>
        <p className="muted">For signed-in staff. Enter at least one contact method.</p>
        <label htmlFor="contact-name">Contact name</label>
        <input id="contact-name" required maxLength={160} value={fields.contact_name} onChange={e => setFields({...fields, contact_name: e.target.value})} disabled={busy}/>
        <label htmlFor="contact-email">Email</label>
        <input id="contact-email" type="email" maxLength={254} value={fields.email} onChange={e => setFields({...fields, email: e.target.value})} disabled={busy}/>
        <label htmlFor="contact-phone">Phone</label>
        <input id="contact-phone" type="tel" maxLength={50} value={fields.phone} onChange={e => setFields({...fields, phone: e.target.value})} disabled={busy}/>
        <label htmlFor="inquiry-message">Message</label>
        <textarea id="inquiry-message" required rows={4} maxLength={5000} value={fields.message} onChange={e => setFields({...fields, message: e.target.value})} disabled={busy}/>
        <button className="cta" disabled={busy || (!fields.email.trim() && !fields.phone.trim())} type="submit">{busy ? "Working…" : "Save inquiry & create draft"}</button>
      </form>
      <h3>Recent inquiries</h3>
      <p className="muted">Latest 100 inquiries for this business. AI-assisted drafts select relevant approved passages and preserve their wording. Review relevance and completeness before approving. Template drafts copy the saved information. Nothing is sent automatically.</p>
      {rows.length === 0 && <p>No inquiries yet.</p>}
      <ul className="approval-list">{rows.map(row => <li className="approval-item" key={row.id}>
        <div className="approval-item-heading"><strong>{row.contact_name}</strong><span className="approval-status">{row.status}</span></div>
        <p>{row.email || row.phone}</p><h4>Inquiry</h4><p className="preserve-lines">{row.message}</p>
        <h4>{row.draft_method === "ai_grounded" ? "AI-assisted response draft" : "Template response draft"}</h4><p className="preserve-lines">{row.draft}</p>
        {row.needs_owner_input && <p role="note">Approval blocked: information is missing, owner confirmation is needed, or AI drafting could not complete. Reject this draft, update approved information or resolve AI availability, and enter a new inquiry. Existing drafts are kept unchanged.</p>}
        {canReview && row.status === "PENDING" && <div className="review-actions">{(["APPROVED", "REJECTED"] as const).map(status => <button key={status} type="button" disabled={busy || (status === "APPROVED" && row.needs_owner_input)} onClick={() => void run(async () => {
          const data = await mutate(`inquiries/${row.id}`, "PATCH", {status});
          setRows(current => current.map(item => item.id === row.id ? data.inquiry : item));
          setNotice(status === "APPROVED" ? "Draft approved. Nothing was sent." : "Draft rejected. Nothing was sent.");
        })}>{status === "APPROVED" ? "Approve draft only" : "Reject draft"}</button>)}</div>}
        {!canReview && row.status === "PENDING" && <p className="muted">Awaiting owner review.</p>}
      </li>)}</ul>
    </>}
  </section>;
}
