"""Print parsed chunks of the demo corpus (debug helper)."""

import json
import sys
from pathlib import Path

from asktherules.ingest.chunk import chunk_blocks
from asktherules.ingest.parse import parse_document

root = Path(__file__).resolve().parent.parent / "corpus" / "demo"
manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
only = sys.argv[1] if len(sys.argv) > 1 else None
for d in manifest["documents"]:
    if only and d["id"] != only:
        continue
    title, blocks = parse_document((root / d["file"]).read_bytes(), d["file"])
    chunks = chunk_blocks(d["id"], 1, blocks)
    print(f"== {d['id']}: {title} ({len(blocks)} blocks, {len(chunks)} chunks)")
    for c in chunks:
        print(f"  [{c.id}] p={c.page} {c.text[:110]}")
