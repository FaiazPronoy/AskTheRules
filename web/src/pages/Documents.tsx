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
  }, []);

  return (
    <div className="ask-grid">
      <section>
        <h1>Documents</h1>
        <p className="muted" style={{ marginTop: 0 }}>
          Every answer comes from these documents. Notices that change an older rule are listed with the
          section they amend; from their effective date the notice is the current rule.
        </p>
        {error && <div className="notice error">Could not load documents: {error}</div>}
        {!docs && !error && (
          <div className="status">
            <Spinner /> Loading documents
          </div>
        )}
        {docs && docs.length === 0 && <div className="card">No documents yet. An admin can upload them.</div>}
        <div className="doc-list">
          {docs?.map((d) => (
            <div className="card doc-item" key={d.id}>
              <div>
                <h3 style={{ marginBottom: 4 }}>{d.title}</h3>
                <div className="meta">
                  {d.id} · v{d.latest_version} · effective {d.effective_date} · {d.language}
                </div>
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
            </div>
          ))}
        </div>
      </section>
      <div className={`viewer-slot${target ? " open" : ""}`} onClick={(e) => e.target === e.currentTarget && setTarget(null)}>
        <SourceViewer target={target} onClose={() => setTarget(null)} emptyText="Choose Read on a document to open it here." />
      </div>
    </div>
  );
}
