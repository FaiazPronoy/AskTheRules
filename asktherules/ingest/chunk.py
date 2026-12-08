"""Structure-aware chunking.

Rules:
- A chunk never crosses a section boundary.
- Each table row is its own chunk, so a fee or a grade weight can be cited exactly.
- Paragraphs in a section are grouped until the chunk would pass max_chars.
"""

from __future__ import annotations

from asktherules.types import Block, Chunk

DEFAULT_MAX_CHARS = 520


def chunk_blocks(
    doc_id: str, version: int, blocks: list[Block], max_chars: int = DEFAULT_MAX_CHARS
) -> list[Chunk]:
    chunks: list[Chunk] = []
    counters: dict[str, int] = {}
    group: list[Block] = []

    def emit(items: list[Block]) -> None:
        if not items:
            return
        first = items[0]
        n = counters.get(first.section_id, 0) + 1
        counters[first.section_id] = n
        chunks.append(
            Chunk(
                id=f"{doc_id}@v{version}#{first.section_id}:{n}",
                doc_id=doc_id,
                version=version,
                section_id=first.section_id,
                section_title=first.section_title,
                page=first.page,
                text=" ".join(b.text for b in items),
                block_start=first.index,
                block_end=items[-1].index,
            )
        )

    for block in blocks:
        if block.kind == "title":
            continue
        if block.kind == "table_row":
            emit(group)
            group = []
            emit([block])
            continue
        if group and (
            block.section_id != group[0].section_id
            or (
                block.page != group[0].page and block.page is not None and group[0].page is not None
            )
            or sum(len(b.text) + 1 for b in group) + len(block.text) > max_chars
        ):
            emit(group)
            group = []
        group.append(block)
    emit(group)
    return chunks


def index_text(doc_title: str, chunk: Chunk) -> str:
    """Text given to the keyword index and the embedder: context plus the passage."""
    return f"{doc_title}. {chunk.section_title}. {chunk.text}"
