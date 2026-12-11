"""Print markdown tables from the saved ProBench evidence, so docs never copy numbers by hand.

python scripts/bench_tables.py > build/tables.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EVIDENCE = Path(__file__).resolve().parent.parent / "evidence"


def pct(x: Any) -> str:
    return f"{100 * x:.1f}%" if isinstance(x, (int, float)) else "n/a"


def load(name: str) -> dict[str, Any] | None:
    p = EVIDENCE / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def meta_line(d: dict[str, Any], name: str) -> str:
    m = d["meta"]
    model = f" {m['model']}" if m.get("model") else ""
    return (
        f"Source: [evidence/{name}.json](../evidence/{name}.json), {m['date']}, "
        f"commit {m['commit']}, provider {m['provider']}{model}."
    )


def offline(name: str = "probench-offline") -> None:
    d = load(name)
    if d is None:
        return
    print(f"### Offline suite (quote mode, no model), test split\n\n{meta_line(d, name)}\n")
    print(
        "| Configuration | Dev threshold | Recall@5 | MRR | Correct | Current rule | "
        "Abstain when needed | Abstain wrongly |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for r in d["runs"]:
        t = r["test"]
        print(
            f"| {r['name']} | {r['threshold_from_dev']} | {pct(t['retrieval']['recall@5'])} | "
            f"{t['retrieval']['mrr']:.3f} | {pct(t['answer']['correct_rate'])} | "
            f"{pct(t['answer']['current_rule_accuracy'])} | "
            f"{pct(t['abstention']['correct_abstain_rate'])} | "
            f"{pct(t['abstention']['wrong_abstain_rate'])} |"
        )
    main = d["runs"][0]
    for title, key in (("By language", "test_by_language"), ("By question type", "test_by_type")):
        print(f"\n{title} (main configuration):\n")
        print("| Slice | n | Recall@5 | Correct | Abstain when needed | Abstain wrongly |")
        print("|---|---|---|---|---|---|")
        for k, s in main[key].items():
            ans = s.get("answerable", 1)
            una = s.get("unanswerable", 1)
            print(
                f"| {k} | {s['n']} | {pct(s['retrieval']['recall@5']) if ans else 'n/a'} | "
                f"{pct(s['answer']['correct_rate']) if ans else 'n/a'} | "
                f"{pct(s['abstention']['correct_abstain_rate']) if una else 'n/a'} | "
                f"{pct(s['abstention']['wrong_abstain_rate']) if ans else 'n/a'} |"
            )
    c = d["cache_replay"]
    print(
        f"\nCache replay: {c['requests']} requests over {c['distinct_groups']} question groups, "
        f"Zipf s = {c['zipf_s']}: hit rate {pct(c['hit_rate'])}.\n"
    )


def online() -> None:
    files = sorted(EVIDENCE.glob("probench-online-*.json"))
    if not files:
        return
    print("### Online suite (written answers), test sample\n")
    print(
        "| Model | n | Recall@5 | Correct | Supported sentences | Citation precision | "
        "Current rule | Abstain when needed | Abstain wrongly | First sentence p50 / p95 | "
        "Model errors | Cost per 100 |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        h = d["headline"]
        lat = h.get("latency_ms") or {}
        n = len(d.get("questions", []))
        print(
            f"| [{d['meta']['model']}](../evidence/{f.name}) | {n} | "
            f"{pct(h['retrieval']['recall@5'])} | {pct(h['answer']['correct_rate'])} | "
            f"{pct(h['answer']['faithfulness'])} | {pct(h['answer']['citation_precision'])} | "
            f"{pct(h['answer']['current_rule_accuracy'])} | "
            f"{pct(h['abstention']['correct_abstain_rate'])} | "
            f"{pct(h['abstention']['wrong_abstain_rate'])} | "
            f"{lat.get('first_sentence_p50')} / {lat.get('first_sentence_p95')} ms | "
            f"{h.get('llm_errors', 0)} | ${h['cost_per_100_usd']} |"
        )
    print("\nWhere each question ended up (model errors fall back to quote mode):\n")
    print(
        "| Model | Model error, quoted instead | Abstained before the model (low support) | "
        "Model answered | Model answered correctly | Model said ABSTAIN on an answerable question |"
    )
    print("|---|---|---|---|---|---|")
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        qs = d.get("questions", [])
        err = [q for q in qs if q["trace"].get("llm_error")]
        ok = [q for q in qs if not q["trace"].get("llm_error")]
        pre = [q for q in ok if q["mode"] == "extractive" and q["abstained"]]
        gen = [q for q in ok if q["mode"] == "generated"]
        answered = [q for q in gen if not q["abstained"]]
        right = [q for q in answered if q["correct"]]
        wrong_abstain = [q for q in gen if q["abstained"] and q["type"] != "unanswerable"]
        print(
            f"| {d['meta']['model']} | {len(err)} | {len(pre)} | {len(answered)} | "
            f"{len(right)} | {len(wrong_abstain)} |"
        )
    print()


if __name__ == "__main__":
    offline()
    online()
