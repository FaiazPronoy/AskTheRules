import { useEffect, useState } from "react";
import { getJSON, type DocSummary } from "../api";
import { SourceViewer, type ViewerTarget } from "../components/SourceViewer";
import { Spinner } from "../components/Spinner";

export function DocumentsPage() {
  const [docs, setDocs] = useState<DocSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState<ViewerTarget | null>(null);

  useEffect(() => {
    getJSON<DocSummary[]>("/api/documents").then(setDocs).catch((e: Error) => setError(e.message));
    const wanted = new URLSearchParams(window.location.hash.split("?")[1] ?? "").get("doc");
    if (wanted) setTarget({ docId: wanted });
  }, []);

  return (
    <div className="ask-grid">
      <section>
        <h1>Documents</h1>
        <p className="lede">
          Every answer comes from these documents. A notice that changes an older rule names the section it
          amends, and from its effective date the notice is the current rule.
        </p>
        {error && <div className="notice error">Could not load documents: {error}</div>}
        {!docs && !error && (
          <div className="status">
            <Spinner /> Loading documents
          </div>
        )}
        {docs && docs.length === 0 && <div className="card">No documents yet. Sign in to Admin to upload one.</div>}
        <ul className="doc-list">
          {docs?.map((d) => (
            <li className={`doc-item${target?.docId === d.id ? " active" : ""}`} key={d.id}>
              <div>
                <div className="meta">
                  <span>{d.id}</span>
                  <span>v{d.latest_version}</span>
                  <span>from {d.effective_date}</span>
                  <span>{d.language}</span>
                </div>
                <h3>{d.title}</h3>
                {d.amends.length > 0 && (
                  <div className="small muted" style={{ marginTop: 6 }}>
                    Amends {d.amends.map((a) => `${a.doc}, section ${a.section}`).join("; ")}
                  </div>
                )}
                <div style={{ display: "flex", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                  <span className={`badge${d.kind === "notice" ? " notice" : ""}`}>{d.kind}</span>
                  {d.adversarial && <span className="badge warn">test document: {d.adversarial}</span>}
                </div>
              </div>
              <button className="btn" type="button" onClick={() => setTarget({ docId: d.id })}>
                Read
              </button>
            </li>
          ))}
        </ul>
      </section>
      <div className={`viewer-slot${target ? " open" : ""}`} onClick={(e) => e.target === e.currentTarget && setTarget(null)}>
        <SourceViewer target={target} onClose={() => setTarget(null)} emptyText="Choose Read on a document to open it here." />
      </div>
    </div>
  );
}
