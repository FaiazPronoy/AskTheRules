import { useEffect, useMemo, useState } from "react";
import { getJSON } from "../api";
import { Spinner } from "../components/Spinner";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Json = any;

interface BenchEntry {
  name: string;
  meta: Json;
  headline: Json;
}

const pct = (x: unknown) => (typeof x === "number" ? `${(x * 100).toFixed(1)}%` : "n/a");
const ms = (x: unknown) => (typeof x === "number" ? `${Math.round(x)} ms` : "n/a");

function Stat({ label, value, frac, lowerIsBetter }: { label: string; value: string; frac?: number; lowerIsBetter?: boolean }) {
  return (
    <div className="stat">
      <div className="value">{value}</div>
      <div className="label">{label}</div>
      {typeof frac === "number" && (
        <div className={`bar${lowerIsBetter ? " inverse" : ""}`} aria-hidden="true">
          <i style={{ width: `${Math.max(0, Math.min(1, frac)) * 100}%` }} />
        </div>
      )}
    </div>
  );
}

function ScoreTable({ title, rows }: { title: string; rows: [string, Json][] }) {
  if (!rows.length) return null;
  return (
    <div className="section">
      <h2>{title}</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Slice</th>
              <th className="num">n</th>
              <th className="num">Recall@5</th>
              <th className="num">Correct</th>
              <th className="num">Citation precision</th>
              <th className="num">Abstain when needed</th>
              <th className="num">Abstain wrongly</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([k, s]) => (
              <tr key={k}>
                <td>{k}</td>
                <td className="num">{s.n ?? ""}</td>
                <td className="num">{pct(s.retrieval?.["recall@5"])}</td>
                <td className="num">{s.answerable === 0 ? "n/a" : pct(s.answer?.correct_rate)}</td>
                <td className="num">{s.answerable === 0 ? "n/a" : pct(s.answer?.citation_precision)}</td>
                <td className="num">{s.unanswerable === 0 ? "n/a" : pct(s.abstention?.correct_abstain_rate)}</td>
                <td className="num">{s.answerable === 0 ? "n/a" : pct(s.abstention?.wrong_abstain_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function EvaluationPage() {
  const [index, setIndex] = useState<BenchEntry[] | null>(null);
  const [name, setName] = useState<string>("");
  const [data, setData] = useState<Json>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [lang, setLang] = useState("all");
  const [qtype, setQtype] = useState("all");
  const [outcome, setOutcome] = useState("all");
  const [openId, setOpenId] = useState<string | null>(null);

  useEffect(() => {
    getJSON<BenchEntry[]>("/api/bench")
      .then((list) => {
        setIndex(list);
        const preferred = list.find((b) => b.name === "probench-offline") ?? list[0];
        if (preferred) setName(preferred.name);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    if (!name) return;
    setLoading(true);
    getJSON<Json>(`/api/bench/${name}`)
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [name]);

  const questions: Json[] = data?.questions ?? [];
  const types = useMemo(() => Array.from(new Set(questions.map((q) => q.type))).sort(), [questions]);
  const shown = questions.filter(
    (q) =>
      (lang === "all" || q.language === lang) &&
      (qtype === "all" || q.type === qtype) &&
      (outcome === "all" || (outcome === "correct") === Boolean(q.correct)),
  );

  const h = data?.headline;
  const m = data?.meta;
  const main = data?.runs?.[0];
  const byLang: [string, Json][] = Object.entries(main?.test_by_language ?? data?.by_language ?? {});
  const byType: [string, Json][] = Object.entries(main?.test_by_type ?? data?.by_type ?? {});

  return (
    <div>
      <h1>Evaluation</h1>
      <p className="lede">
        ProBench: 308 questions in English, Bangla, Banglish and mixed language, 23 percent of them
        unanswerable from the documents. Thresholds are tuned on the dev split; the numbers below are on
        the test split. Questions were written by a model and checked by a script; a human check is still
        pending.
      </p>
      {error && <div className="notice error">Could not load results: {error}</div>}
      {!index && !error && (
        <div className="status">
          <Spinner /> Loading results
        </div>
      )}
      {index && index.length === 0 && <div className="card">No saved benchmark runs yet. Run asktherules bench.</div>}
      {index && index.length > 0 && (
        <div className="filters">
          <label className="field">
            Run
            <select className="select input" value={name} onChange={(e) => setName(e.target.value)}>
              {index.map((b) => (
                <option key={b.name} value={b.name}>
                  {b.name} ({b.meta?.date?.slice(0, 10) ?? "no date"})
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      {loading && (
        <div className="status">
          <Spinner /> Loading run
        </div>
      )}
      {data && !loading && (
        <>
          <div className="meta">
            <span>{m?.date}</span>
            <span>{m?.machine}</span>
            <span>commit {m?.commit}</span>
            <span>
              {m?.provider}
              {m?.model ? ` ${m.model}` : ""}
            </span>
            <span>config {h?.config ?? main?.config ?? ""}</span>
          </div>
          <div className="stats">
            <Stat label="Answer correct (test)" value={pct(h?.answer?.correct_rate)} frac={h?.answer?.correct_rate} />
            <Stat
              label="Abstains when it should"
              value={pct(h?.abstention?.correct_abstain_rate)}
              frac={h?.abstention?.correct_abstain_rate}
            />
            <Stat
              lowerIsBetter
              label="Abstains when it should not"
              value={pct(h?.abstention?.wrong_abstain_rate)}
              frac={h?.abstention?.wrong_abstain_rate}
            />
            <Stat label="Right section in top 5" value={pct(h?.retrieval?.["recall@5"])} frac={h?.retrieval?.["recall@5"]} />
            <Stat label="Sentences supported" value={pct(h?.answer?.faithfulness)} frac={h?.answer?.faithfulness} />
            <Stat label="Current rule used" value={pct(h?.answer?.current_rule_accuracy)} frac={h?.answer?.current_rule_accuracy} />
            <Stat label="First sentence p95" value={ms(h?.latency_ms?.first_sentence_p95)} />
            <Stat label="Cost per 100 questions" value={`$${(h?.cost_per_100_usd ?? 0).toFixed(4)}`} />
          </div>

          {data.runs && (
            <div className="section">
              <h2>Ablations</h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Configuration</th>
                      <th className="num">Threshold</th>
                      <th className="num">Recall@5</th>
                      <th className="num">MRR</th>
                      <th className="num">Correct</th>
                      <th className="num">Abstain when needed</th>
                      <th className="num">Abstain wrongly</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.runs.map((r: Json) => (
                      <tr key={r.name}>
                        <td>{r.name}</td>
                        <td className="num">{r.threshold_from_dev}</td>
                        <td className="num">{pct(r.test.retrieval["recall@5"])}</td>
                        <td className="num">{r.test.retrieval.mrr.toFixed(3)}</td>
                        <td className="num">{pct(r.test.answer.correct_rate)}</td>
                        <td className="num">{pct(r.test.abstention.correct_abstain_rate)}</td>
                        <td className="num">{pct(r.test.abstention.wrong_abstain_rate)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <ScoreTable title="By language" rows={byLang} />
          <ScoreTable title="By question type" rows={byType} />

          {questions.length > 0 && (
            <div className="section">
              <h2>Questions</h2>
              <div className="filters">
                <label className="field">
                  Language
                  <select className="select input" value={lang} onChange={(e) => setLang(e.target.value)}>
                    {["all", "en", "bn", "banglish", "mixed"].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Type
                  <select className="select input" value={qtype} onChange={(e) => setQtype(e.target.value)}>
                    {["all", ...types].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  Outcome
                  <select className="select input" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
                    <option value="all">all</option>
                    <option value="correct">correct</option>
                    <option value="wrong">wrong</option>
                  </select>
                </label>
                <span className="meta" style={{ alignSelf: "end", paddingBottom: 10 }}>
                  {shown.length} shown
                </span>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Question</th>
                      <th>Type</th>
                      <th>Split</th>
                      <th>Result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.slice(0, 200).map((q) => (
                      <FragmentRow key={q.id} q={q} open={openId === q.id} onToggle={() => setOpenId(openId === q.id ? null : q.id)} />
                    ))}
                  </tbody>
                </table>
              </div>
              {shown.length > 200 && <p className="meta">Showing the first 200. Narrow the filters to see more.</p>}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function FragmentRow({ q, open, onToggle }: { q: Json; open: boolean; onToggle: () => void }) {
  return (
    <>
      <tr>
        <td>
          <button
            type="button"
            className="source-row"
            style={{ padding: "4px 0", display: "block", minHeight: 24 }}
            aria-expanded={open}
            onClick={onToggle}
          >
            {q.question}
          </button>
          <span className="meta">
            <span>{q.id}</span>
            <span>{q.language}</span>
          </span>
        </td>
        <td>{q.type}</td>
        <td>{q.split ?? ""}</td>
        <td className={q.correct ? "ok" : "bad"}>
          {q.correct ? "correct" : "wrong"}
          {q.abstained ? ", abstained" : ""}
        </td>
      </tr>
      {open && (
        <tr>
          <td colSpan={4}>
            <div className="grid-2">
              <div>
                <h3>Expected</h3>
                <p style={{ margin: 0 }}>{q.gold_answer}</p>
                {q.gold_sections && <p className="meta">{q.gold_sections.join(", ") || "no section (unanswerable)"}</p>}
              </div>
              <div>
                <h3>System</h3>
                <p style={{ margin: 0 }}>{q.abstained ? "(abstained)" : q.answer}</p>
                <p className="meta">
                  cited {(q.citations ?? []).join(", ") || "nothing"}
                  {typeof q.support === "number" ? `, support ${q.support}` : ""}
                </p>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
