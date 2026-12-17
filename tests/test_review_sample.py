from __future__ import annotations

import csv
from pathlib import Path

from asktherules.bench.dataset import load_questions
from asktherules.bench.verify import write_review_sample
from asktherules.retrieval.store import SQLiteStore

OK = "reviewer_ok (y/n)"


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_rewriting_the_sample_keeps_the_reviewers_marks(store: SQLiteStore, tmp_path: Path) -> None:
    # Every offline bench run rewrites the sample; a reviewer's marks must survive it.
    path = tmp_path / "review.csv"
    questions = load_questions()
    write_review_sample(store, questions, 42, path=path)
    first = rows(path)
    first[0][OK] = "y"
    first[1][OK] = "n"
    first[1]["reviewer_note"] = "gold answer misses the fee"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(first[0]))
        w.writeheader()
        w.writerows(first)

    write_review_sample(store, questions, 42, path=path)
    again = {r["id"]: r for r in rows(path)}
    assert again[first[0]["id"]][OK] == "y"
    assert again[first[1]["id"]][OK] == "n"
    assert again[first[1]["id"]]["reviewer_note"] == "gold answer misses the fee"
    assert len(again) == len(first)


def sample(store: SQLiteStore, tmp_path: Path) -> Path:
    path = tmp_path / "review.csv"
    write_review_sample(store, load_questions(), 42, path=path)
    return path


def test_save_mark_changes_one_row_and_keeps_the_rest(store: SQLiteStore, tmp_path: Path) -> None:
    from asktherules.bench.review import save_mark

    path = sample(store, tmp_path)
    before = rows(path)
    save_mark(path, before[3]["id"], "n", "wrong section")
    after = rows(path)
    assert after[3][OK] == "n" and after[3]["reviewer_note"] == "wrong section"
    assert [r["id"] for r in after] == [r["id"] for r in before]
    assert all(a == b for i, (a, b) in enumerate(zip(after, before, strict=True)) if i != 3)


def test_save_mark_refuses_unknown_ids_and_values(store: SQLiteStore, tmp_path: Path) -> None:
    import pytest

    from asktherules.bench.review import save_mark

    path = sample(store, tmp_path)
    first = rows(path)[0]["id"]
    with pytest.raises(ValueError):
        save_mark(path, "no-such-id", "y", "")
    with pytest.raises(ValueError):
        save_mark(path, first, "maybe", "")
    save_mark(path, first, "", "")  # clearing a mark is allowed


def test_items_carry_the_whole_gold_passage(store: SQLiteStore, tmp_path: Path) -> None:
    from asktherules.bench.review import load_items

    path = sample(store, tmp_path)
    items = load_items(path, store)
    assert len(items) == len(rows(path))
    answerable = [i for i in items if i["gold_sections"]]
    assert answerable
    for item in answerable:
        excerpt = item["gold_text_excerpt"].split(" | ")[0]
        assert item["passages"][0]["text"].startswith(excerpt[:200])
        assert len(item["passages"][0]["text"]) >= len(excerpt)
    assert all(i["passages"] == [] for i in items if not i["gold_sections"])
