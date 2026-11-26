import { useCallback, useEffect, useMemo, useState } from "react";

const COLORS = {
  POSITIVE: "#28ad7c", BOUNCED: "#eb886d", PORTAL_REDIRECT: "#e9b74f",
  REFERRAL_ONLY: "#9b83e6", AUTO_REPLY: "#7e9ab8", UNKNOWN_REPLY: "#90a0b4",
  NO_REPLY: "#b9c0cc", SENT: "#6f9fe9", GENERATED: "#8879ed", DRAFT_FAILED: "#d87965",
};
const LABELS = {
  POSITIVE: "Positive", BOUNCED: "Bounced", PORTAL_REDIRECT: "Portal redirect",
  REFERRAL_ONLY: "Referral only", AUTO_REPLY: "Auto reply", UNKNOWN_REPLY: "Other reply",
  NO_REPLY: "No reply", SENT: "Sent", GENERATED: "Generated", DRAFT_FAILED: "Draft failed",
};

function MetricCard({ title, value, icon, tone, foot }) {
  return <article className="metric-card">
    <div className="metric-top"><span>{title}</span><span className={`metric-icon ${tone}`}>{icon}</span></div>
    <div className="metric-value">{value}</div>
    <div className="metric-foot"><span className={`foot-dot ${tone}-dot`} />{foot}</div>
  </article>;
}

function StatusChart({ breakdown }) {
  const total = breakdown.reduce((sum, item) => sum + item.count, 0);
  let cursor = 0;
  const slices = breakdown.map(({ status, count }) => {
    const end = cursor + (total ? count / total * 360 : 0);
    const slice = `${COLORS[status] || "#a8b2c1"} ${cursor}deg ${end}deg`;
    cursor = end;
    return slice;
  });
  const background = total ? `conic-gradient(${slices.join(",")})` : "conic-gradient(#e9edf3 0deg 360deg)";
  return <article className="panel status-panel">
    <div className="panel-heading"><div><h2>Outreach status</h2><p>Where each company stands</p></div><span className="panel-menu">···</span></div>
    <div className="status-content">
      <div className="donut-wrap"><div className="donut" style={{ background }}><div className="donut-center"><strong>{total}</strong><span>companies</span></div></div></div>
      <div className="legend">{breakdown.length ? breakdown.map(({ status, count }) => <div className="legend-row" key={status}><i className="legend-dot" style={{ background: COLORS[status] || "#a8b2c1" }} /><span>{LABELS[status] || status}</span><b>{count}</b></div>) : <span className="empty-state">No outreach data yet</span>}</div>
    </div>
  </article>;
}

function CampaignChart({ metrics }) {
  const max = Math.max(metrics.emails_generated, metrics.emails_sent, 1);
  const height = (value) => Math.max(value ? 8 : 3, value / max * 112);
  return <article className="panel activity-panel">
    <div className="panel-heading"><div><h2>Campaign snapshot</h2><p>Generated drafts compared with sends</p></div><span className="period-pill">All time</span></div>
    <div className="bar-chart" role="img" aria-label={`Generated ${metrics.emails_generated}, sent ${metrics.emails_sent}`}>
      <div className="bar-group"><div className="bar violet-fill" style={{ height: height(metrics.emails_generated) }}><span className="bar-value">{metrics.emails_generated}</span></div><span className="bar-label">Generated</span></div>
      <div className="bar-group"><div className="bar blue-fill" style={{ height: height(metrics.emails_sent) }}><span className="bar-value">{metrics.emails_sent}</span></div><span className="bar-label">Sent</span></div>
    </div>
    <div className="chart-footer"><span><i className="legend-square violet-fill" />Generated</span><span><i className="legend-square blue-fill" />Sent</span><span className="chart-note">Based on local CSV logs</span></div>
  </article>;
}

function statusClass(status) {
  return String(status || "UNKNOWN_REPLY").toLowerCase().replace(/[^a-z0-9_]/g, "");
}

function CompanyTable({ companies }) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    const term = query.trim().toLocaleLowerCase();
    if (!term) return companies;
    return companies.filter((company) => `${company.company_name} ${company.contact_email} ${company.role_type} ${company.status}`.toLocaleLowerCase().includes(term));
  }, [companies, query]);

  return <section className="panel table-panel" id="companies">
    <div className="panel-heading table-heading"><div><h2>Company outreach</h2><p>Latest known status for each contact</p></div>
      <label className="search-box"><span>⌕</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search companies" aria-label="Search companies" /></label>
    </div>
    <div className="table-scroll"><table><thead><tr><th>COMPANY</th><th>ROLE</th><th>STATUS</th><th>LAST SENT</th><th>NEXT ACTION</th></tr></thead>
      <tbody>{filtered.length ? filtered.map((company, index) => {
        const status = String(company.status || "UNKNOWN_REPLY").toUpperCase();
        const initials = company.company_name.split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
        const action = company.action_needed || (status === "GENERATED" ? "Review draft before sending" : status === "SENT" ? "Awaiting a response" : "—");
        return <tr key={`${company.contact_email}-${index}`}>
          <td><div className="company-cell"><span className="company-avatar">{initials}</span><span>{company.company_name}<small className="company-email">{company.contact_email}</small></span></div></td>
          <td>{(company.role_type || "").replaceAll("_", " ").toUpperCase() || "—"}</td>
          <td><span className={`status-badge status-${statusClass(status)}`}>{LABELS[status] || status.replaceAll("_", " ")}</span></td>
          <td>{formatDate(company.sent_at)}</td><td className="action-text" title={company.reply_summary || action}>{action}</td>
        </tr>;
      }) : <tr><td colSpan="5" className="empty-state">{query ? "No companies match your search." : "No outreach records yet. Generate drafts to get started."}</td></tr>}</tbody>
    </table></div>
    <div className="table-footer">Showing {filtered.length} of {companies.length} companies</div>
  </section>;
}

function DraftManager({ drafts, preview, operation, jobProgress, feedback, onGenerate, onPreviewSend, onSend, confirmSend, onCloseConfirmation }) {
  const readyDrafts = drafts.filter((draft) => draft.status === "generated");
  return <section className="panel drafts-panel" id="drafts">
    <div className="panel-heading drafts-heading">
      <div><h2>Drafts &amp; sending</h2><p>Generate with Groq, review each draft, then send a daily batch through Gmail.</p></div>
      <div className="draft-actions">
        <button className="action-button secondary" onClick={onGenerate} disabled={Boolean(operation)}>{operation === "generate" ? "Generating drafts…" : "✳ Generate drafts"}</button>
        <button className="action-button primary" onClick={onPreviewSend} disabled={Boolean(operation) || !readyDrafts.length}>{operation === "preview" ? "Loading batch…" : "↗ Review send batch"}</button>
      </div>
    </div>
    {feedback && <div className="action-feedback" role="status">{feedback}</div>}
    {operation && operation !== "preview" && <div className="action-note">{jobProgress?.message || (operation === "generate" ? "Generation runs on the backend and can take a few minutes for a large company list." : "Sending runs on the backend with a delay between messages.")}{jobProgress?.total ? ` · ${jobProgress.completed}/${jobProgress.total}` : ""}{jobProgress?.sent !== undefined ? ` · ${jobProgress.sent} sent` : ""}</div>}
    <div className="draft-list">
      {drafts.length ? drafts.map((draft, index) => <details className="draft-row" key={`${draft.contact_email}-${index}`}>
        <summary>
          <span className="draft-company"><b>{draft.company_name || "Unnamed company"}</b><small>{draft.contact_email || "No contact email"}</small></span>
          <span className={`status-badge status-${statusClass(draft.status === "generated" ? "GENERATED" : "DRAFT_FAILED")}`}>{draft.status === "generated" ? "Ready to review" : "Generation failed"}</span>
          <span className="draft-subject">{draft.subject || "No subject generated"}</span>
          <span className="draft-chevron">⌄</span>
        </summary>
        <div className="draft-detail">
          {draft.status === "generated" ? <><h3>{draft.subject}</h3><p className="personalization">Personalization: {draft.personalization_details || "—"}</p><pre>{draft.email_body}</pre></> : <p className="draft-error">{draft.email_body}</p>}
        </div>
      </details>) : <div className="draft-empty">No drafts yet. Use “Generate drafts” to create the first set.</div>}
    </div>
    {confirmSend && <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onCloseConfirmation(); }}>
      <section className="send-modal" role="dialog" aria-modal="true" aria-labelledby="send-modal-title">
        <div className="modal-eyebrow">FINAL REVIEW</div><h2 id="send-modal-title">Send {preview?.batch?.length || 0} emails?</h2>
        <p>This will send the listed messages from the Gmail account configured in your local <code>.env</code>. This action cannot be undone.</p>
        <div className="send-recipient-list">{(preview?.batch || []).map((item, index) => <div key={`${item.contact_email}-${index}`}><b>{item.company_name}</b><small>{item.contact_email}</small><span>{item.subject}</span></div>)}</div>
        {preview?.remaining > preview?.batch?.length && <p className="remaining-note">{preview.remaining - preview.batch.length} more eligible drafts will remain for a later batch.</p>}
        <div className="modal-actions"><button className="action-button secondary" onClick={onCloseConfirmation} disabled={operation === "send"}>Cancel</button><button className="action-button danger" onClick={onSend} disabled={operation === "send"}>{operation === "send" ? "Sending…" : `Confirm and send ${preview?.batch?.length || 0}`}</button></div>
      </section>
    </div>}
  </section>;
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value.replace(" ", "T"));
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(date);
}

function App() {
  const [data, setData] = useState(null);
  const [drafts, setDrafts] = useState([]);
  const [sendPreview, setSendPreview] = useState(null);
  const [confirmSend, setConfirmSend] = useState(false);
  const [operation, setOperation] = useState("");
  const [jobProgress, setJobProgress] = useState(null);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [updatedAt, setUpdatedAt] = useState(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch("/api/analytics", { cache: "no-store" });
      if (!response.ok) throw new Error(`Analytics API returned ${response.status}`);
      setData(await response.json());
      setError("");
      setUpdatedAt(new Date());
    } catch (fetchError) {
      setError(fetchError.message || "Could not connect to the backend API.");
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshWorkflow = useCallback(async () => {
    const [draftResponse, previewResponse] = await Promise.all([fetch("/api/drafts", { cache: "no-store" }), fetch("/api/send-preview", { cache: "no-store" })]);
    if (!draftResponse.ok || !previewResponse.ok) throw new Error("Could not load draft and send information from the backend.");
    const [draftPayload, previewPayload] = await Promise.all([draftResponse.json(), previewResponse.json()]);
    setDrafts(draftPayload.drafts || []);
    setSendPreview(previewPayload);
  }, []);

  const runAction = useCallback(async (kind, url, body) => {
    setOperation(kind);
    setJobProgress(null);
    setFeedback("");
    try {
      const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
      let payload = await response.json();
      if (!response.ok) throw new Error(payload.error || `Action failed (${response.status})`);
      if (payload.job_id) {
        const jobId = payload.job_id;
        while (true) {
          await new Promise((resolve) => window.setTimeout(resolve, 1000));
          const jobResponse = await fetch(`/api/jobs/${jobId}`, { cache: "no-store" });
          const job = await jobResponse.json();
          if (!jobResponse.ok) throw new Error(job.error || "Could not read background job status.");
          setJobProgress(job.progress || null);
          if (job.state === "failed") throw new Error(job.error || "Backend job failed.");
          if (job.state === "succeeded") { payload = job.result || {}; break; }
        }
      }
      setFeedback(payload.message || (kind === "generate" ? `Generated ${payload.generated} of ${payload.total} drafts.` : `Sent ${payload.sent} emails.`));
      if (kind === "send") setConfirmSend(false);
      await Promise.all([refresh(), refreshWorkflow()]);
    } catch (actionError) {
      setFeedback(actionError.message || "The action failed. Check the backend terminal for details.");
    } finally {
      setOperation("");
    }
  }, [refresh, refreshWorkflow]);

  const openSendReview = useCallback(async () => {
    setOperation("preview");
    setFeedback("");
    try {
      const response = await fetch("/api/send-preview", { cache: "no-store" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "Could not prepare the send preview.");
      setSendPreview(payload);
      if (!payload.ready) setFeedback(payload.message);
      else setConfirmSend(true);
    } catch (previewError) {
      setFeedback(previewError.message || "Could not load the send preview.");
    } finally {
      setOperation("");
    }
  }, []);

  useEffect(() => {
    refresh();
    refreshWorkflow().catch((loadError) => setFeedback(loadError.message));
    const timer = window.setInterval(() => refresh(), 30000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const metrics = data?.metrics || { emails_generated: 0, emails_sent: 0, positive_response_rate: 0, positive_responses: 0, bounce_rate: 0, bounces: 0, followups_sent: 0 };
  const generatedFoot = "Ready for review";
  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#overview" aria-label="Reachwise home"><span className="brand-mark"><span /><span /><span /></span><span>reachwise<span className="brand-dot">.</span></span></a>
      <div className="workspace-label">WORKSPACE</div>
      <nav className="main-nav" aria-label="Main navigation"><a className="nav-item active" href="#overview"><span className="nav-icon">◫</span>Overview</a><a className="nav-item" href="#drafts"><span className="nav-icon">✉</span>Drafts</a><a className="nav-item" href="#companies"><span className="nav-icon">▤</span>Companies</a></nav>
      <div className="sidebar-bottom"><div className="local-card"><span className="local-indicator" /><div><b>Python API</b><small>{error ? "Disconnected" : "Connected · local CSV data"}</small></div></div><div className="profile"><div className="avatar">RW</div><div><b>Outreach</b><small>Personal dashboard</small></div><span className="profile-more">···</span></div></div>
    </aside>
    <main className="main-content" id="overview">
      <header className="topbar"><div className="breadcrumbs">Workspace <span>/</span> <strong>Overview</strong></div><div className="topbar-actions"><span className="data-status"><span />{error ? "Backend disconnected" : updatedAt ? "Backend connected" : "Connecting…"}</span><button className="refresh-button" onClick={refresh} disabled={loading}><span aria-hidden="true">↻</span>{loading ? "Refreshing…" : "Refresh data"}</button></div></header>
      <section className="page-heading"><div><div className="eyebrow">OUTREACH PERFORMANCE</div><h1>Your outreach, at a glance.</h1><p>Live campaign metrics from your Python backend and local CSV data.</p></div><div className="updated-label">{updatedAt ? `Updated ${new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(updatedAt)}` : "Connecting to backend…"}</div></section>
      {error && <div className="api-error" role="alert"><strong>Backend unavailable.</strong> Start `python dashboard_server.py`, then refresh. <span>{error}</span></div>}
      <section className="metric-grid" aria-label="Outreach metrics">
        <MetricCard title="Emails generated" value={metrics.emails_generated.toLocaleString()} icon="✳" tone="violet" foot={generatedFoot} />
        <MetricCard title="Emails sent" value={metrics.emails_sent.toLocaleString()} icon="↗" tone="blue" foot="Logged successfully" />
        <MetricCard title="Positive response rate" value={<>{metrics.positive_response_rate.toFixed(1)}<small>%</small></>} icon="↗" tone="green" foot={`${metrics.positive_responses} positive ${metrics.positive_responses === 1 ? "reply" : "replies"}`} />
        <MetricCard title="Bounce rate" value={<>{metrics.bounce_rate.toFixed(1)}<small>%</small></>} icon="⌁" tone="orange" foot={`${metrics.bounces} bounced ${metrics.bounces === 1 ? "message" : "messages"}`} />
        <MetricCard title="Follow-ups sent" value={metrics.followups_sent.toLocaleString()} icon="⤴" tone="pink" foot="Logged follow-ups" />
      </section>
      <section className="charts-grid"><StatusChart breakdown={data?.status_breakdown || []} /><CampaignChart metrics={metrics} /></section>
      <DraftManager drafts={drafts} preview={sendPreview} operation={operation} jobProgress={jobProgress} feedback={feedback} onGenerate={() => runAction("generate", "/api/generate")} onPreviewSend={openSendReview} onSend={() => runAction("send", "/api/send", { confirm: true })} confirmSend={confirmSend} onCloseConfirmation={() => setConfirmSend(false)} />
      <CompanyTable companies={data?.companies || []} />
      <footer className="page-footer">Reachwise Analytics <span>·</span> React frontend connected to your local Python API</footer>
    </main>
  </div>;
}

export default App;
