"""
Retrieval over the MedlinePlus knowledge base (R12: RAG, and R8: tool use).

    build_index()        split the documents, embed them and store them in ChromaDB
    search(query, ...)   return the most similar passages as EvidenceChunk objects
    search_medlineplus   the same search exposed as a LangChain tool

Documents: 06_Knowledge_Base/documents/*.md (downloaded by download_medlineplus.py)
Vector DB: 06_Knowledge_Base/chroma_db/ (created automatically on first search)
Embedding model: nomic-embed-text through Ollama (env OLLAMA_EMBED_MODEL).
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import List, Optional

from langchain_core.tools import tool

_ollama = importlib.import_module("05_Services.ollama_service")
EvidenceChunk = importlib.import_module("04_Schemas").EvidenceChunk

KB_DIR = Path(__file__).resolve().parent.parent / "06_Knowledge_Base"
DOCS_DIR = KB_DIR / "documents"
DB_DIR = KB_DIR / "chroma_db"
COLLECTION = "medlineplus"
CHUNK_SIZE = 900          # characters per chunk (about 200 tokens)
DEFAULT_EMBED_MODEL = "nomic-embed-text"


# ---------------------------------------------------------------------------
# 1. Load and split the documents
# ---------------------------------------------------------------------------
def load_documents() -> List[dict]:
    """Read every .md file and its header (title, url, system)."""
    docs = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        _, header, body = path.read_text(encoding="utf-8").split("---", 2)
        meta = dict(line.split(": ", 1) for line in header.strip().splitlines())
        docs.append({"title": meta["title"], "url": meta["url"],
                     "system": meta["system"], "text": body.strip()})
    return docs


def split_text(text: str, size: int = CHUNK_SIZE) -> List[str]:
    """Group whole paragraphs into chunks of about `size` characters.
    Splitting on paragraphs keeps each sentence complete."""
    chunks, current = [], ""
    for paragraph in text.split("\n\n"):
        if current and len(current) + len(paragraph) > size:
            chunks.append(current.strip())
            current = ""
        current += paragraph + "\n\n"
    if current.strip():
        chunks.append(current.strip())
    return chunks


# ---------------------------------------------------------------------------
# 2. Embeddings and vector store
# ---------------------------------------------------------------------------
def get_embeddings():
    from langchain_ollama import OllamaEmbeddings
    return OllamaEmbeddings(model=os.getenv("OLLAMA_EMBED_MODEL", DEFAULT_EMBED_MODEL),
                            base_url=_ollama.base_url())


def get_collection():
    import chromadb
    client = chromadb.PersistentClient(path=str(DB_DIR))
    # We pass our own vectors, so Chroma's default embedding model is not used.
    return client.get_or_create_collection(COLLECTION, embedding_function=None,
                                           metadata={"hnsw:space": "cosine"})


def build_index(force: bool = False) -> int:
    """Create the index if it is empty (or `force`). Returns the number of chunks."""
    collection = get_collection()
    if collection.count() > 0 and not force:
        return collection.count()
    if force and collection.count() > 0:
        collection.delete(ids=collection.get()["ids"])

    ids, texts, metadatas = [], [], []
    for doc in load_documents():
        for i, chunk in enumerate(split_text(doc["text"])):
            ids.append(f"{doc['url']}#{i}")
            texts.append(chunk)
            metadatas.append({"title": doc["title"], "url": doc["url"], "system": doc["system"]})

    # nomic-embed-text expects a task prefix: "search_document" for stored text.
    vectors = get_embeddings().embed_documents([f"search_document: {t}" for t in texts])
    collection.add(ids=ids, documents=texts, metadatas=metadatas, embeddings=vectors)
    return collection.count()


# ---------------------------------------------------------------------------
# 3. Search
# ---------------------------------------------------------------------------
def search(query: str, system: Optional[str] = None, k: int = 4) -> List["EvidenceChunk"]:
    """Return the k passages most similar to `query`, optionally only from one
    system ('renal' or 'hepatic'). Source ids are S1, S2, ... in rank order."""
    build_index()  # no-op when the index already exists
    vector = get_embeddings().embed_query(f"search_query: {query}")
    where = {"system": system} if system else None
    hits = get_collection().query(query_embeddings=[vector], n_results=k, where=where)

    chunks = []
    for rank, (text, meta, distance) in enumerate(
            zip(hits["documents"][0], hits["metadatas"][0], hits["distances"][0]), start=1):
        chunks.append(EvidenceChunk(source_id=f"S{rank}", title=meta["title"], url=meta["url"],
                                    system=meta["system"], text=text,
                                    score=round(1 - distance, 3)))
    return chunks


@tool
def search_medlineplus(query: str, system: Optional[str] = None, k: int = 4) -> List[dict]:
    """Search the MedlinePlus knowledge base. `system` can be 'renal' or 'hepatic'."""
    return [chunk.model_dump() for chunk in search(query, system, k)]


if __name__ == "__main__":
    # python -m 05_Services.retrieval_service  -> (re)build the index
    print(f"Indexed chunks: {build_index(force=True)}")
