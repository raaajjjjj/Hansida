"""Lightweight ChromaDB vector store backed by ONNX all-MiniLM-L6-v2 (no PyTorch)."""

from __future__ import annotations

import asyncio
import os
import re
from typing import Any

import chromadb
from chromadb.utils import embedding_functions
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import DATA_DIR

_CHROMA_PATH = os.getenv("CHROMA_DB_PATH", os.path.join(DATA_DIR, "chromadb"))
_client: Any = None
_embedder: Any = None

splitter = RecursiveCharacterTextSplitter(
    chunk_size=750,
    chunk_overlap=100,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def _get_client() -> Any:
    global _client
    if _client is None:
        os.makedirs(_CHROMA_PATH, exist_ok=True)
        _client = chromadb.PersistentClient(path=_CHROMA_PATH)
    return _client


def _get_embedder():
    global _embedder
    if _embedder is None:
        # Chroma's built-in ONNX MiniLM-L6-v2 avoids ~3 GB PyTorch dependencies
        _embedder = embedding_functions.DefaultEmbeddingFunction()
    return _embedder


def _sanitize_collection_name(phone: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", phone)
    return f"user_{cleaned}"[:60]


def store_document(phone: str, text: str, filename: str) -> int:
    client = _get_client()
    embedder = _get_embedder()
    collection_name = _sanitize_collection_name(phone)

    try:
        client.delete_collection(collection_name)
    except Exception:
        pass

    collection = client.get_or_create_collection(
        name=collection_name,
        embedding_function=embedder,
        metadata={"filename": filename},
    )

    chunks = [c for c in splitter.split_text(text) if c.strip()]
    if not chunks:
        return 0

    print(f"[EMB] Storing {len(chunks)} chunks for {phone}...")
    batch_size = 64
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        collection.add(
            documents=batch,
            ids=[f"chunk_{start + i}" for i in range(len(batch))],
            metadatas=[
                {"filename": filename, "chunk_index": start + i, "phone": phone}
                for i in range(len(batch))
            ],
        )

    print(f"[EMB] Stored {len(chunks)} chunks!")
    return len(chunks)


async def store_document_async(phone: str, text: str, filename: str) -> int:
    return await asyncio.to_thread(store_document, phone, text, filename)


def retrieve_context(phone: str, query: str, top_k: int = 5) -> str:
    client = _get_client()
    embedder = _get_embedder()
    collection_name = _sanitize_collection_name(phone)

    try:
        collection = client.get_collection(name=collection_name, embedding_function=embedder)
    except Exception:
        return ""

    count = collection.count()
    if count == 0:
        return ""

    results = collection.query(query_texts=[query], n_results=min(top_k, count))
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    if not docs:
        return ""

    formatted = []
    for doc, meta in zip(docs, metas):
        idx = meta.get("chunk_index", "?") if isinstance(meta, dict) else "?"
        formatted.append(f"[Excerpt #{int(idx) + 1 if isinstance(idx, int) else idx}]\n{doc}")
    return "\n\n".join(formatted)


async def retrieve_context_async(phone: str, query: str, top_k: int = 5) -> str:
    return await asyncio.to_thread(retrieve_context, phone, query, top_k)


def has_document(phone: str) -> bool:
    client = _get_client()
    collection_name = _sanitize_collection_name(phone)
    try:
        col = client.get_collection(collection_name)
        return col.count() > 0
    except Exception:
        return False


def get_filename(phone: str) -> str:
    client = _get_client()
    collection_name = _sanitize_collection_name(phone)
    try:
        col = client.get_collection(collection_name)
        return (col.metadata or {}).get("filename", "Unknown")
    except Exception:
        return "None"


def delete_document(phone: str) -> None:
    client = _get_client()
    collection_name = _sanitize_collection_name(phone)
    try:
        client.delete_collection(collection_name)
        print(f"[EMB] Deleted doc for {phone}")
    except Exception:
        pass
