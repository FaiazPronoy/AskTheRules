import { useCallback, useEffect, useRef, useState } from "react";
import { CircleSlash, Search } from "lucide-react";
import { ask, getJSON, HttpError, type Answer, type AskEvent, type Citation, type Info } from "../api";
import { SourceViewer, type ViewerTarget } from "../components/SourceViewer";
import { Spinner } from "../components/Spinner";

const EXAMPLES = [
  "What is the retake fee now?",
  "probation e porle koto credit nite parbo?",
  "সমাবর্তনের রেজিস্ট্রেশন ফি কত?",
  "CSE220 er prerequisite ki?",
  "What time does the university bus leave in the morning?",
];

const STATUS: Record<string, string> = {
  searching: "Searching documents",
  writing: "Writing answer",
  checking: "Checking claims",
  cached: "Answer from cache",
};

const LANG: Record<string, string> = { en: "English", bn: "Bangla", banglish: "Banglish", mixed: "Mixed" };

interface Live {
  sentences: { text: string; citations: number[]; supported: boolean }[];
  citations: Record<number, Citation>;
  dropped: number;
  fallback: string | null;
  language: string | null;
}

const EMPTY: Live = { sentences: [], citations: {}, dropped: 0, fallback: null, language: null };

export function AskPage() {
  const [question, setQuestion] = useState("");
  const [extractive, setExtractive] = useState(false);
  const [info, setInfo] = useState<Info | null>(null);
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [live, setLive] = useState<Live>(EMPTY);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState<ViewerTarget | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    getJSON<Info>("/api/info").then(setInfo).catch(() => setInfo(null));
    return () => abortRef.current?.abort();
  }, []);

  const submit = useCallback(
    async (q: string) => {
      const text = q.trim();
      if (!text || running) return;
      abortRef.current?.abort();
      const ctl = new AbortController();
      abortRef.current = ctl;
      setRunning(true);
      setError(null);
      setAnswer(null);
      setLive(EMPTY);
      setTarget(null);
      setStatus("searching");
      const onEvent = (ev: AskEvent) => {
        switch (ev.type) {
          case "status":
            setStatus(ev.state);
            break;
          case "retrieved":
            setLive((l) => ({ ...l, language: ev.language }));
            break;
          case "sentence":
            setLive((l) => {
              const cites = { ...l.citations };
              for (const c of ev.new_citations) cites[c.n] = c;
              return {
                ...l,
                citations: cites,
                sentences: [...l.sentences, { text: ev.text, citations: ev.citations, supported: true }],
              };
            });
            break;
          case "flag":
            setLive((l) => ({
              ...l,
              sentences: l.sentences.map((s, i) => (i === ev.index ? { ...s, supported: ev.supported } : s)),
            }));
            break;
          case "dropped":
            setLive((l) => ({ ...l, dropped: l.dropped + 1 }));
            break;
          case "fallback":
            // The model failed part way: drop what it streamed, the quoted answer follows.
            setLive((l) => ({ ...l, fallback: ev.reason, sentences: [], citations: {}, dropped: 0 }));
            break;
          case "done":
            setAnswer(ev.answer);
            setStatus(null);
            break;
        }
      };
      try {
        await ask(text, extractive ? "extractive" : "auto", onEvent, ctl.signal);
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        if (e instanceof HttpError && e.status === 429) {
          setError(
            `Too many questions in a short time. Try again in ${e.retryAfter ?? 60} seconds.`,
          );
        } else if (e instanceof HttpError && e.status === 402) {
          setError("Today's model budget is used up. Switch on quote mode to keep asking.");
        } else {
          setError(`The question could not be answered: ${(e as Error).message}`);
        }
      } finally {
        setRunning(false);
        setStatus(null);
      }
    },
    [running, extractive],
  );

  const cites = answer ? Object.fromEntries(answer.citations.map((c) => [c.n, c])) : live.citations;
  const sentences = answer ? answer.sentences : live.sentences;
  const language = answer?.language ?? live.language;
  const open = (c: Citation) => setTarget({ docId: c.doc_id, version: c.version, citation: c });

  return (
    <div className="ask-grid">
      <section>
        <h1>Ask about a university rule</h1>
        <p className="lede">
          Every sentence of the answer links to the passage it comes from. Ask in English, Bangla, Banglish
          or a mix.
        </p>
        <form
          className="ask-form"
          onSubmit={(e) => {
            e.preventDefault();
            void submit(question);
          }}
        >
          <label htmlFor="q" className="sr-only">
            Question
          </label>
          <div className="ask-row">
            <textarea
              id="q"
              className="input"
              rows={2}
              maxLength={500}
              placeholder="e.g. retake fee koto ekhon?"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void submit(question);
                }
              }}
            />
            <button className="btn primary" type="submit" disabled={running || !question.trim()}>
              {running ? <Spinner label="Answering" /> : <Search size={18} aria-hidden="true" />}
              Ask
            </button>
          </div>
          <label className="mode-toggle">
            <input type="checkbox" checked={extractive} onChange={(e) => setExtractive(e.target.checked)} />
            <span>Quote mode: answer with exact sentences from the documents, no model</span>
            {info && info.mode === "extractive" && <span className="tag">no model key set</span>}
          </label>
        </form>

        {!answer && !running && !error && live.sentences.length === 0 && (
          <ul className="examples" aria-label="Example questions">
            {EXAMPLES.map((ex) => (
              <li key={ex}>
                <button
                  type="button"
                  className="example"
                  onClick={() => {
                    setQuestion(ex);
                    void submit(ex);
                  }}
                >
                  {ex}
                </button>
              </li>
            ))}
          </ul>
        )}

        <div className="status" aria-live="polite" style={{ marginTop: 16 }}>
          {status && (
            <>
              <Spinner /> {STATUS[status] ?? status}
            </>
          )}
        </div>

        {error && (
          <div className="notice error" role="alert">
            {error}
          </div>
        )}

        {answer?.abstained ? (
          <div className="abstain answer" role="region" aria-label="No answer">
            <span className="stamp" aria-hidden="true">
              Not on file
            </span>
            <h2>
              <CircleSlash size={22} aria-hidden="true" /> Not in the documents
            </h2>
            {answer.notes.map((n) => (
              <p key={n} style={{ margin: "0 0 8px" }}>
                {n}
              </p>
            ))}
            {answer.closest.length > 0 && (
              <>
                <h3 style={{ marginTop: 16 }}>Closest passages</h3>
                <ul className="closest">
                  {answer.closest.map((c) => (
                    <li key={c.chunk_id}>
                      <button className="example" type="button" onClick={() => open(c)}>
                        {c.doc_title}, {c.section_title}
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        ) : (
          sentences.length > 0 && (
            <article className="card answer" aria-live="polite">
              <div className="answer-head meta">
                {language && <span>{LANG[language] ?? language}</span>}
                {answer && <span>{answer.mode === "generated" ? `${answer.provider} ${answer.model}` : "quoted, no model"}</span>}
                {answer && <span>corpus {answer.corpus_version.slice(0, 8)}</span>}
              </div>
              <div className="answer-body">
                {sentences.map((s, i) => (
                  <p key={i}>
                    <span className={s.supported ? undefined : "flagged"}>{s.text}</span>
                    {s.citations.map((n) => (
                      <button
                        key={n}
                        className="cite"
                        type="button"
                        aria-label={`Source ${n}`}
                        aria-pressed={target?.citation?.n === n}
                        onClick={() => cites[n] && open(cites[n])}
                      >
                        {n}
                      </button>
                    ))}
                    {i === sentences.length - 1 && status && !answer && (
                      <span className="caret" aria-hidden="true" />
                    )}
                    {!s.supported && (
                      <span className="flag-note">The checker could not confirm this sentence from the source.</span>
                    )}
                  </p>
                ))}
              </div>
              {answer && (
                <ul className="notes">
                  {answer.notes.map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                  {live.dropped > 0 && (
                    <li>{live.dropped} sentence(s) were removed because their sources did not support them.</li>
                  )}
                  {answer.fallback_reason && <li>The model failed, so this answer quotes the documents.</li>}
                </ul>
              )}
              {answer && <Versions citations={answer.citations} onOpen={open} />}
              {answer && answer.citations.length > 0 && (
                <div className="sources">
                  <h3 style={{ margin: 0 }}>Sources</h3>
                  <ol>
                    {answer.citations.map((c) => (
                      <li key={c.n}>
                        <button type="button" className="source-row" onClick={() => open(c)}>
                          <span className="num">{c.n}</span>
                          <span>
                            <b>{c.doc_title}</b>, {c.section_title}
                            <small>
                              {c.doc_id} v{c.version}
                              {c.page ? `, page ${c.page}` : ""}
                              {c.superseded_by ? `, replaced by ${c.superseded_by}` : ""}
                            </small>
                          </span>
                          <span className="when">{c.effective_date}</span>
                        </button>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </article>
          )
        )}
      </section>
      <div className={`viewer-slot${target ? " open" : ""}`} onClick={(e) => e.target === e.currentTarget && setTarget(null)}>
        <SourceViewer target={target} onClose={() => setTarget(null)} />
      </div>
    </div>
  );
}

/** The current rule beside the rule it replaced, when an answer cites both. */
function Versions({ citations, onOpen }: { citations: Citation[]; onOpen: (c: Citation) => void }) {
  const pairs = citations
    .filter((c) => c.superseded_by)
    .map((old) => ({ old, now: citations.find((c) => c.doc_id === old.superseded_by) }))
    .filter((p): p is { old: Citation; now: Citation } => Boolean(p.now));
  if (!pairs.length) return null;
  return (
    <>
      {pairs.map(({ old, now }) => (
        <div className="versions" key={`${old.n}-${now.n}`}>
          <button type="button" className="version source-reset" onClick={() => onOpen(now)}>
            <b>Current rule</b>
            {now.doc_title}, {now.section_title}
            <span className="meta"><span>from {now.effective_date}</span></span>
          </button>
          <button type="button" className="version old source-reset" onClick={() => onOpen(old)}>
            <b>Replaced</b>
            {old.doc_title}, {old.section_title}
            <span className="meta"><span>from {old.effective_date}</span></span>
          </button>
        </div>
      ))}
    </>
  );
}
