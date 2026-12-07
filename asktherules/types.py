"""Core data types shared by every module."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Language = Literal["en", "bn", "banglish", "mixed"]
DocKind = Literal["policy", "notice"]


@dataclass(slots=True)
class Amendment:
    """A newer document replaces a rule in a section of an older one."""

    doc: str
    section: str


@dataclass(slots=True)
class DocumentMeta:
    id: str
    title: str
    kind: DocKind
    language: str
    effective_date: str  # ISO date, YYYY-MM-DD
    source: str  # file path or URL
    amends: list[Amendment] = field(default_factory=list)
    adversarial: str | None = None


@dataclass(slots=True)
class Block:
    """A paragraph, list item or table row from a parsed document."""

    index: int
    section_id: str
    section_title: str
    page: int | None
    text: str
    kind: Literal["paragraph", "table_row", "title"] = "paragraph"


@dataclass(slots=True)
class Chunk:
    id: str  # "{doc_id}@v{version}#{section_id}:{n}"
    doc_id: str
    version: int
    section_id: str
    section_title: str
    page: int | None
    text: str
    block_start: int
    block_end: int  # inclusive


@dataclass(slots=True)
class Passage:
    """A retrieved chunk with its document metadata and scores."""

    chunk: Chunk
    doc_title: str
    effective_date: str
    doc_kind: str
    score: float = 0.0
    keyword_rank: int | None = None
    vector_rank: int | None = None
    rerank_score: float | None = None
    superseded_by: str | None = None  # doc id of a newer notice that amends this section
    supersedes: list[str] = field(default_factory=list)  # chunk ids this passage overrides

    @property
    def key(self) -> str:
        return f"{self.chunk.doc_id}#{self.chunk.section_id}"


@dataclass(slots=True)
class Citation:
    n: int  # 1-based number shown to the user
    chunk_id: str
    doc_id: str
    doc_title: str
    section_id: str
    section_title: str
    page: int | None
    version: int
    effective_date: str
    text: str
    highlight: list[tuple[int, int]] = field(default_factory=list)
    superseded_by: str | None = None


@dataclass(slots=True)
class AnswerSentence:
    text: str
    citations: list[int]
    supported: bool = True
    check_note: str | None = None


@dataclass(slots=True)
class Answer:
    question: str
    language: Language
    mode: Literal["extractive", "generated"]
    abstained: bool
    sentences: list[AnswerSentence]
    citations: list[Citation]
    notes: list[str] = field(default_factory=list)
    closest: list[Citation] = field(default_factory=list)
    corpus_version: str = ""
    provider: str | None = None
    model: str | None = None
    fallback_reason: str | None = None

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.sentences)
