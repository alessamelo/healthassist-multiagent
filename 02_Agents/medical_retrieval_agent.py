"""
Medical Retrieval Agent (R12: RAG over MedlinePlus).

Builds a search query from the abnormal values of one system (renal or
hepatic) plus the reported symptoms, and calls the search_medlineplus tool,
filtered to that system. Returns a list of EvidenceChunk (S1, S2, ...).

If the knowledge base or Ollama is not available it returns an empty list;
the evidence checker then reports "insufficient evidence" instead of failing.
"""

from __future__ import annotations

import importlib
import logging
from typing import Any, Callable, List, Optional

EvidenceChunk = importlib.import_module("04_Schemas").EvidenceChunk
_ollama = importlib.import_module("05_Services.ollama_service")

log = logging.getLogger(__name__)


def build_query(analysis, system: str, symptoms_text: str) -> str:
    """e.g. 'creatinine high potassium high meaning causes | swollen ankles'"""
    values = " ".join(f"{f.canonical_test or f.test} {f.flag.value}"
                      for f in analysis.abnormal(system))
    query = f"{values} meaning causes"
    if symptoms_text:
        query += f" | {symptoms_text[:200]}"
    return query


def _default_search(query: str, system: str, k: int) -> List[dict]:
    tool = importlib.import_module("05_Services.retrieval_service").search_medlineplus
    return tool.invoke({"query": query, "system": system, "k": k})


class MedicalRetrievalAgent:
    name = "medical_retrieval_agent"

    def __init__(self, search_fn: Optional[Callable[..., List[dict]]] = None, k: int = 4):
        """search_fn(query, system, k) -> list of dicts; tests pass a fake one."""
        self.search_fn = search_fn
        self.k = k

    def run(self, analysis, system: str, symptoms_text: str = "") -> List[EvidenceChunk]:
        search = self.search_fn
        if search is None:
            if not _ollama.llm_enabled():
                return []
            search = _default_search
        query = build_query(analysis, system, symptoms_text)
        try:
            return [EvidenceChunk(**hit) for hit in search(query, system, self.k)]
        except Exception as exc:  # noqa: BLE001 - missing index / Ollama down
            log.warning("Retrieval failed (%s: %s); continuing without evidence.",
                        type(exc).__name__, exc)
            return []
