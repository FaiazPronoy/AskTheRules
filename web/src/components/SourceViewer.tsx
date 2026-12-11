import { useEffect, useMemo, useRef, useState } from "react";
import { X } from "lucide-react";
import { getJSON, type Citation, type DocDetail } from "../api";
import { Spinner } from "./Spinner";

export interface ViewerTarget {
  docId: string;
  version?: number;
  citation?: Citation;
}

/** Split text into plain and highlighted parts for the given substrings. */
function marked(text: string, needles: string[]) {
  const ranges: [number, number][] = [];
  for (const n of needles) {
    const t = n.trim();
    if (t.length < 8) continue;
    const at = text.indexOf(t);
    if (at >= 0) ranges.push([at, at + t.length]);
  }
  if (!ranges.length) return [text];
  ranges.sort((a, b) => a[0] - b[0]);
  const out: (string | JSX.Element)[] = [];
  let pos = 0;
  ranges.forEach(([a, b], i) => {
    if (a < pos) return;
    if (a > pos) out.push(text.slice(pos, a));
    out.push(<mark key={i}>{text.slice(a, b)}</mark>);
    pos = b;
  });
  if (pos < text.length) out.push(text.slice(pos));
  return out;
}

export function SourceViewer({
  target,
  onClose,
  emptyText = "Select a source number in the answer. Its passage opens here, on the card it came from.",
}: {
  target: ViewerTarget | null;
  onClose: () => void;
  emptyText?: string;
}) {
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const bodyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!target) return;
    let live = true;
    setLoading(true);
    setError(null);
    const q = target.version ? `?version=${target.version}` : "";
    getJSON<DocDetail>(`/api/documents/${encodeURIComponent(target.docId)}${q}`)
      .then((d) => live && setDoc(d))
      .catch((e: Error) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [target?.docId, target?.version]);

  const hit = useMemo(() => {
    const c = target?.citation;
    if (!c || !doc) return null;
    const chunk = doc.chunks.find((k) => k.id === c.chunk_id);
    const needles = c.highlight.map(([a, b]) => c.text.slice(a, b));
    return { start: chunk?.block_start ?? -1, end: chunk?.block_end ?? -1, needles };
  }, [doc, target?.citation]);

  useEffect(() => {
    const el = bodyRef.current?.querySelector(".hit");
    if (el) el.scrollIntoView({ block: "center" });
  }, [hit, doc]);

  useEffect(() => {
    if (!target) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [target, onClose]);

  if (!target) {
    return (
      <aside className="viewer" aria-label="Source viewer">
        <div className="viewer-empty">
          <svg className="drawer-art" viewBox="0 0 168 104" aria-hidden="true" focusable="false">
            <rect className="box" x="18.5" y="40.5" width="131" height="58" rx="2" />
            <g className="drawer">
              <rect className="da-card" x="40.5" y="18.5" width="87" height="44" rx="1" />
              <rect className="da-rule" x="40" y="18" width="88" height="3" />
              <rect className="front" x="10.5" y="52.5" width="147" height="46" rx="2" />
              <rect className="holder" x="66.5" y="60.5" width="35" height="14" rx="1" />
              <rect className="handle" x="70" y="82" width="28" height="7" rx="3.5" />
            </g>
          </svg>
          <b>No card pulled yet</b>
          {emptyText}
        </div>
      </aside>
    );
  }

  let lastSection = "";
  const c = target.citation;
  return (
    <aside className="viewer pulled" key={`${target.docId}-${c?.n ?? "doc"}`} aria-label="Source viewer">
      <div className="viewer-head">
        <div>
          <div className="callno">
            <span>
              <b>{target.docId}</b> v{doc?.version ?? target.version ?? "?"}
              {c?.page ? `, page ${c.page}` : ""}
            </span>
            <span>{doc?.effective_date ?? c?.effective_date}</span>
          </div>
          <h3>{doc?.title ?? target.docId}</h3>
          {c?.superseded_by && (
            <div className="superseded-label">
              See also <a href={`#/documents?doc=${encodeURIComponent(c.superseded_by)}`}>{c.superseded_by}</a>, which replaced this rule.
            </div>
          )}
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="Close source viewer">
          <X size={20} aria-hidden="true" />
        </button>
      </div>
      <div className="viewer-body" ref={bodyRef}>
        {loading && (
          <div className="status">
            <Spinner /> Opening document
          </div>
        )}
        {error && <div className="notice error">Could not open the document: {error}</div>}
        {doc &&
          !loading &&
          doc.blocks.map((b) => {
            const head = b.section_title !== lastSection ? b.section_title : null;
            lastSection = b.section_title;
            const isHit = hit !== null && b.index >= hit.start && b.index <= hit.end;
            return (
              <div key={b.index}>
                {head && <h4>{head}</h4>}
                <p className={isHit ? "hit" : undefined}>{isHit ? marked(b.text, hit!.needles) : b.text}</p>
              </div>
            );
          })}
      </div>
    </aside>
  );
}
