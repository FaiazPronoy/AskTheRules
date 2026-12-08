import { useCallback, useEffect, useRef, useState } from "react";
import { LogOut, Trash2, Upload } from "lucide-react";
import { getJSON, HttpError, postJSON, type DocSummary, type Job, type Trace } from "../api";
import { Spinner } from "../components/Spinner";

export function AdminPage() {
  const [admin, setAdmin] = useState<boolean | null>(null);
  useEffect(() => {
    getJSON<{ admin: boolean }>("/api/admin/me")
      .then((r) => setAdmin(r.admin))
      .catch(() => setAdmin(false));
  }, []);
  if (admin === null)
    return (
      <div className="status">
        <Spinner /> Checking session
      </div>
    );
  return admin ? <Dashboard onLogout={() => setAdmin(false)} /> : <Login onDone={() => setAdmin(true)} />;
}

function Login({ onDone }: { onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="card" style={{ maxWidth: 420 }}>
      <h1>Admin</h1>
      <p className="muted small" style={{ marginTop: 0 }}>
        Sign in to upload documents, watch ingestion jobs and read request traces.
      </p>
      <form
        style={{ display: "grid", gap: 12 }}
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await postJSON("/api/admin/login", { password });
            onDone();
          } catch (err) {
            setError(
              err instanceof HttpError && err.status === 429
                ? "Too many attempts. Wait a minute."
                : err instanceof HttpError && err.status === 401
                  ? "Wrong password."
                  : (err as Error).message,
            );
          } finally {
            setBusy(false);
          }
        }}
      >
        <label className="field">
          Password
          <input
            className="input"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && (
          <div className="notice error" role="alert">
            {error}
          </div>
        )}
        <button className="btn primary" type="submit" disabled={busy || !password}>
          {busy && <Spinner label="Signing in" />} Sign in
        </button>
      </form>
    </div>
  );
}

function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [docs, setDocs] = useState<DocSummary[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [loggingOut, setLoggingOut] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [d, j, t] = await Promise.all([
        getJSON<DocSummary[]>("/api/documents"),
        getJSON<Job[]>("/api/admin/jobs"),
        getJSON<Trace[]>("/api/admin/traces"),
      ]);
      setDocs(d);
      setJobs(j);
      setTraces(t);
    } catch (e) {
      if (e instanceof HttpError && e.status === 401) onLogout();
      else setError((e as Error).message);
    }
  }, [onLogout]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const pending = jobs.some((j) => j.status === "queued" || j.status === "running");
  useEffect(() => {
    if (!pending) return;
    const t = window.setInterval(() => void refresh(), 1500);
    return () => window.clearInterval(t);
  }, [pending, refresh]);

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <h1 style={{ margin: 0 }}>Admin</h1>
        <button
          className="btn"
          type="button"
          style={{ marginLeft: "auto" }}
          disabled={loggingOut}
          onClick={async () => {
            setLoggingOut(true);
            try {
              await postJSON("/api/admin/logout", {});
            } finally {
              onLogout();
            }
          }}
        >
          {loggingOut ? <Spinner label="Signing out" /> : <LogOut size={18} aria-hidden="true" />} Sign out
        </button>
      </div>
      {error && <div className="notice error">{error}</div>}

      <div className="grid-2 section">
        <UploadForm onQueued={() => void refresh()} />
        <div className="card">
          <h2>Ingestion jobs</h2>
          {jobs.length === 0 && <p className="muted small">No jobs yet.</p>}
          <div style={{ display: "grid", gap: 10 }}>
            {jobs.slice(0, 8).map((j) => (
              <div key={j.id} style={{ display: "grid", gap: 4 }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <b className="small">{j.doc_id ?? j.filename ?? j.kind}</b>
                  <span className={`badge${j.status === "error" ? " warn" : j.status === "done" ? " notice" : ""}`}>
                    {j.status}
                  </span>
                  {(j.status === "queued" || j.status === "running") && <Spinner label="Job running" />}
                </div>
                <div className="progress" aria-label="Progress">
                  <i style={{ width: `${Math.round(j.progress * 100)}%` }} />
                </div>
                <div className="meta">
                  {j.created_at}
                  {j.detail ? ` · ${j.detail}` : ""}
                  {j.error ? ` · ${j.error}` : ""}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="section">
        <h2>Documents</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Document</th>
                <th>Kind</th>
                <th>Effective</th>
                <th className="num">Version</th>
                <th>
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td>
                    {d.title}
                    <div className="meta">{d.id}</div>
                  </td>
                  <td>{d.kind}</td>
                  <td className="mono small">{d.effective_date}</td>
                  <td className="num">v{d.latest_version}</td>
                  <td>
                    <button
                      className="btn danger"
                      type="button"
                      disabled={deleting === d.id}
                      onClick={async () => {
                        if (!window.confirm(`Delete ${d.id} and all its versions? This cannot be undone.`)) return;
                        setDeleting(d.id);
                        try {
                          const res = await fetch(`/api/admin/documents/${encodeURIComponent(d.id)}`, {
                            method: "DELETE",
                            credentials: "same-origin",
                          });
                          if (!res.ok) throw new Error(`delete failed (${res.status})`);
                          await refresh();
                        } catch (e) {
                          setError((e as Error).message);
                        } finally {
                          setDeleting(null);
                        }
                      }}
                    >
                      {deleting === d.id ? <Spinner label="Deleting" /> : <Trash2 size={16} aria-hidden="true" />}
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="section">
        <h2>Recent requests</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Question</th>
                <th>Result</th>
                <th className="num">First sentence</th>
                <th className="num">Total</th>
                <th className="num">Cost</th>
              </tr>
            </thead>
            <tbody>
              {traces.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted">
                    No requests yet.
                  </td>
                </tr>
              )}
              {traces.slice(0, 50).map((t) => (
                <tr key={String(t.id)}>
                  <td className="mono small">{String(t.created_at ?? "").slice(11, 19)}</td>
                  <td>{String(t.question ?? "")}</td>
                  <td className="small">
                    {t.abstained ? "abstained" : String(t.mode ?? "")}
                    {t.cache_hit ? ", cached" : ""}
                    {t.llm_error ? ", model failed" : ""}
                  </td>
                  <td className="num">{Math.round(Number(t.first_sentence_ms ?? 0))} ms</td>
                  <td className="num">{Math.round(Number(t.total_ms ?? 0))} ms</td>
                  <td className="num">${Number(t.cost_usd ?? 0).toFixed(5)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function UploadForm({ onQueued }: { onQueued: () => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ kind: "info" | "error"; text: string } | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  return (
    <form
      ref={formRef}
      className="card"
      style={{ display: "grid", gap: 12 }}
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setMessage(null);
        try {
          const res = await fetch("/api/admin/documents", {
            method: "POST",
            credentials: "same-origin",
            body: new FormData(e.currentTarget),
          });
          const body = await res.json().catch(() => ({}));
          if (!res.ok) {
            const detail = typeof body.detail === "string" ? body.detail : `upload failed (${res.status})`;
            throw new Error(detail);
          }
          setMessage({ kind: "info", text: `Queued as job ${body.job_id}.` });
          formRef.current?.reset();
          onQueued();
        } catch (err) {
          setMessage({ kind: "error", text: (err as Error).message });
        } finally {
          setBusy(false);
        }
      }}
    >
      <h2>Upload a document</h2>
      <label className="field">
        File (PDF, HTML, text or Markdown, at most 10 MB)
        <input className="input" type="file" name="file" accept=".pdf,.html,.htm,.txt,.md" required />
      </label>
      <div className="grid-2">
        <label className="field">
          Document id
          <input className="input" name="doc_id" pattern="[a-z0-9-]{3,64}" placeholder="notice-exam-2027" required />
        </label>
        <label className="field">
          Effective date
          <input className="input" type="date" name="effective_date" required />
        </label>
      </div>
      <label className="field">
        Title
        <input className="input" name="title" maxLength={200} required />
      </label>
      <div className="grid-2">
        <label className="field">
          Kind
          <select className="select input" name="kind" defaultValue="policy">
            <option value="policy">policy</option>
            <option value="notice">notice</option>
          </select>
        </label>
        <label className="field">
          Language
          <select className="select input" name="language" defaultValue="en">
            <option value="en">English</option>
            <option value="bn">Bangla</option>
          </select>
        </label>
      </div>
      <label className="field">
        Amends (notices only, doc-id#section-id, comma separated)
        <input className="input" name="amends" placeholder="handbook-2025#probation" />
      </label>
      {message && (
        <div className={`notice ${message.kind}`} role={message.kind === "error" ? "alert" : "status"}>
          {message.text}
        </div>
      )}
      <button className="btn primary" type="submit" disabled={busy}>
        {busy ? <Spinner label="Uploading" /> : <Upload size={18} aria-hidden="true" />}
        Upload and ingest
      </button>
    </form>
  );
}
