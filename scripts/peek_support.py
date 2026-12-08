"""Print the support score and top passages for questions (debug helper)."""

import sys

from asktherules.config import get_settings
from asktherules.language.normalize import index_tokens
from asktherules.retrieval.retriever import RetrievalConfig, Retriever
from asktherules.service import open_store

settings = get_settings()
store = open_store(settings)
r = Retriever(store)
for q in sys.argv[1:]:
    res = r.search(q, RetrievalConfig(embedder=settings.embedder))
    print(f"{res.support:.2f} {q}")
    print("   expanded:", res.query.expanded)
    print("   tokens:", index_tokens(res.query.expanded))
    for p in res.passages[:4]:
        print(f"   {p.rerank_score or 0:.2f} {p.chunk.id} {p.chunk.text[:70]}")
