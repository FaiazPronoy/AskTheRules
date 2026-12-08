"""M0 embedding test: compare candidate embedders on a small Bangla and Banglish sample.

Each query has one gold section in the demo corpus. Every chunk of the corpus is a
candidate. Reports recall@1, recall@5 and MRR per language, plus load time, encode speed
and the process memory after loading.

    .venv\\Scripts\\python scripts\\embedding_test.py hashing onnx:e5-small onnx:minilm-l12
"""

from __future__ import annotations

import gc
import json
import sys
import time
from pathlib import Path

import numpy as np

from asktherules.bench.evidence import meta, save
from asktherules.ingest.chunk import chunk_blocks, index_text
from asktherules.ingest.parse import parse_document
from asktherules.providers.embed import get_embedder

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus" / "demo"

# (language, query, gold "doc#section"). Written for this test only; ProBench is separate.
SAMPLE = [
    ("en", "How many credits can a student on probation take?", "notice-probation-2026#change"),
    ("bn", "প্রবেশনে থাকলে কত ক্রেডিট নেওয়া যায়?", "notice-probation-2026#change"),
    ("banglish", "Probation e porle koto credit nite parbo?", "notice-probation-2026#change"),
    ("en", "Is the W grade counted in the CGPA?", "handbook-2025#course-withdrawal"),
    ("mixed", "W গ্রেড কি CGPA তে count হয়?", "handbook-2025#course-withdrawal"),
    ("banglish", "W grade CGPA te count hoy?", "handbook-2025#course-withdrawal"),
    ("en", "If I retake a course, which grade counts?", "handbook-2025#retake"),
    ("bn", "রিটেক করলে আগের গ্রেড কি থাকে?", "handbook-2025#retake"),
    ("banglish", "retake korle ager grade ki thake?", "handbook-2025#retake"),
    ("en", "What is the tuition per credit?", "fees-2025#tuition"),
    ("bn", "প্রতি ক্রেডিটের টিউশন ফি কত টাকা?", "fees-2025#tuition"),
    ("banglish", "per credit tuition fee koto taka?", "fees-2025#tuition"),
    ("en", "How many guests can I bring to convocation?", "convocation-2025#guests"),
    ("bn", "সমাবর্তনে কয়জন অতিথি আনা যাবে?", "convocation-2025#guests"),
    ("banglish", "convocation e koyjon guest ana jabe?", "convocation-2025#guests"),
    ("en", "How many books can I borrow from the library?", "notice-library-2025#borrowing"),
    ("bn", "লাইব্রেরি থেকে কয়টি বই ধার নেওয়া যায়?", "notice-library-2025#borrowing"),
    ("banglish", "library theke koyta boi nite parbo?", "notice-library-2025#borrowing"),
    ("en", "What is the minimum attendance required?", "handbook-2025#attendance"),
    ("bn", "ন্যূনতম কত শতাংশ উপস্থিতি লাগবে?", "handbook-2025#attendance"),
    ("banglish", "minimum koto percent attendance lagbe?", "handbook-2025#attendance"),
    ("en", "How many credits can be transferred from another university?", "transfer-2023#limits"),
    ("bn", "অন্য বিশ্ববিদ্যালয় থেকে কত ক্রেডিট ট্রান্সফার করা যায়?", "transfer-2023#limits"),
    ("banglish", "onno university theke koto credit transfer kora jay?", "transfer-2023#limits"),
    ("en", "What is the prerequisite of CSE220?", "cse-outlines#cse220"),
    ("bn", "সিএসই ২২০ এর প্রিরিকুইজিট কী?", "cse-outlines#cse220"),
    ("banglish", "cse-220 er prereq ki?", "cse-outlines#cse220"),
    ("en", "Library hours during final exam week", "notice-library-2025#hours"),
    ("bn", "ফাইনাল পরীক্ষার সময় লাইব্রেরি কখন খোলা থাকে?", "notice-library-2025#hours"),
    ("banglish", "final exam er somoy library koyta porjonto khola?", "notice-library-2025#hours"),
]


def load_chunks() -> tuple[list[str], list[str]]:
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    keys, texts = [], []
    for d in manifest["documents"]:
        _title, blocks = parse_document((CORPUS / d["file"]).read_bytes(), d["file"])
        for c in chunk_blocks(d["id"], 1, blocks):
            keys.append(f"{c.doc_id}#{c.section_id}")
            texts.append(index_text(d["title"], c))
    return keys, texts


def rss_mb() -> float:
    try:
        import ctypes
        import ctypes.wintypes

        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.wintypes.DWORD),
                ("PageFaultCount", ctypes.wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        handle = ctypes.c_void_p(ctypes.windll.kernel32.GetCurrentProcess())
        ctypes.windll.kernel32.K32GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb)
        return round(pmc.WorkingSetSize / 1e6, 1)
    except (AttributeError, OSError):
        return -1.0


def evaluate(name: str, keys: list[str], texts: list[str]) -> dict[str, object]:
    base = rss_mb()
    t0 = time.perf_counter()
    emb = get_embedder(name)
    load_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    P = emb.embed_passages(texts)
    passage_s = time.perf_counter() - t1
    t2 = time.perf_counter()
    Q = emb.embed_queries([q for _, q, _ in SAMPLE])
    query_ms = (time.perf_counter() - t2) * 1000 / len(SAMPLE)
    sims = Q @ P.T
    per_lang: dict[str, dict[str, float]] = {}
    for (lang, _q, gold), row in zip(SAMPLE, sims, strict=True):
        order = np.argsort(-row)
        ranked: list[str] = []
        for i in order:
            if keys[i] not in ranked:
                ranked.append(keys[i])
        rank = ranked.index(gold) + 1 if gold in ranked else 10**6
        s = per_lang.setdefault(lang, {"n": 0, "r1": 0, "r5": 0, "mrr": 0.0})
        s["n"] += 1
        s["r1"] += rank <= 1
        s["r5"] += rank <= 5
        s["mrr"] += 1 / rank
    total = {"n": 0.0, "r1": 0.0, "r5": 0.0, "mrr": 0.0}
    for s in per_lang.values():
        for k in total:
            total[k] += s[k]

    def fmt(s: dict[str, float]) -> dict[str, float]:
        return {
            "n": s["n"],
            "recall@1": round(s["r1"] / s["n"], 3),
            "recall@5": round(s["r5"] / s["n"], 3),
            "mrr": round(s["mrr"] / s["n"], 3),
        }

    return {
        "embedder": name,
        "dim": emb.dim,
        "load_seconds": round(load_s, 2),
        "passages": len(texts),
        "passage_encode_seconds": round(passage_s, 2),
        "query_ms_each": round(query_ms, 1),
        "process_rss_mb_before": base,
        "process_rss_mb_after": rss_mb(),
        "overall": fmt(total),
        "by_language": {k: fmt(v) for k, v in sorted(per_lang.items())},
    }


def main() -> None:
    names = sys.argv[1:] or ["hashing", "onnx:e5-small", "onnx:minilm-l12"]
    keys, texts = load_chunks()
    results = []
    for name in names:
        print(f"testing {name} ...", flush=True)
        r = evaluate(name, keys, texts)
        print(json.dumps(r["overall"]), "by language:", json.dumps(r["by_language"]))
        print(
            f"  load {r['load_seconds']}s, passages {r['passage_encode_seconds']}s, "
            f"query {r['query_ms_each']} ms, rss {r['process_rss_mb_after']} MB",
            flush=True,
        )
        results.append(r)
        gc.collect()
    out = save(
        "m0-embedding-test.json"
        if len(names) > 1
        else f"m0-embedding-test-{names[0].replace(':', '-')}.json",
        {
            "meta": meta(
                seed=None,
                provider="local",
                note="30 queries, 10 per main language "
                "group, gold = one section; all corpus chunks are candidates",
            ),
            "results": results,
        },
    )
    print("saved", out)


if __name__ == "__main__":
    main()
