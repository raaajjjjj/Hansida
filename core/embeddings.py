import os
import asyncio
import chromadb
from chromadb.utils import embedding_functions
from langchain_text_splitters import RecursiveCharacterTextSplitter
from dotenv import load_dotenv

load_dotenv()

# ── ChromaDB client ───────────────────────────────────────
client = chromadb.PersistentClient(
    path=os.getenv("CHROMA_DB_PATH", "./chromadb")
)

# ── Embedding function ────────────────────────────────────
embedder = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-MiniLM-L6-v2"
)

# ── Text splitter ─────────────────────────────────────────
splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", ".", " "]
)


def _sanitize_collection_name(phone: str) -> str:
    """Create a valid ChromaDB collection name from a phone number."""
    return f"user_{phone.replace('+', '').replace(' ', '')}"


# ── Store document ────────────────────────────────────────
def store_document(phone: str, text: str, filename: str) -> int:
    collection_name = _sanitize_collection_name(phone)

    try:
        client.delete_collection(collection_name)
    except ValueError:
        pass  # Collection doesn't exist yet

    collection = client.get_or_create_collection(
        name=collection_name,
        embedding_function=embedder,
        metadata={"filename": filename}
    )

    chunks = splitter.split_text(text)
    print(f"[EMB] Storing {len(chunks)} chunks for {phone}...")

    collection.add(
        documents=chunks,
        ids=[f"chunk_{i}" for i in range(len(chunks))],
        metadatas=[{
            "filename": filename,
            "chunk_index": i,
            "phone": phone
        } for i in range(len(chunks))]
    )

    print(f"[EMB] Stored {len(chunks)} chunks!")
    return len(chunks)


async def store_document_async(phone: str, text: str, filename: str) -> int:
    """Non-blocking wrapper for store_document."""
    return await asyncio.to_thread(store_document, phone, text, filename)


# ── Retrieve context ──────────────────────────────────────
def retrieve_context(phone: str, query: str, top_k: int = 5) -> str:
    collection_name = _sanitize_collection_name(phone)

    try:
        collection = client.get_collection(
            name=collection_name,
            embedding_function=embedder
        )
    except ValueError:
        print(f"[EMB] No collection found for {phone}")
        return ""

    count = collection.count()
    if count == 0:
        return ""

    results = collection.query(
        query_texts=[query],
        n_results=min(top_k, count)
    )

    if not results['documents'] or not results['documents'][0]:
        return ""

    return "\n\n".join(results['documents'][0])


async def retrieve_context_async(phone: str, query: str, top_k: int = 5) -> str:
    """Non-blocking wrapper for retrieve_context."""
    return await asyncio.to_thread(retrieve_context, phone, query, top_k)


# ── Has document ──────────────────────────────────────────
def has_document(phone: str) -> bool:
    """Check if a user has stored document chunks in ChromaDB."""
    collection_name = _sanitize_collection_name(phone)
    try:
        col = client.get_collection(collection_name)
        return col.count() > 0
    except ValueError:
        return False


# ── Get filename ──────────────────────────────────────────
def get_filename(phone: str) -> str:
    collection_name = _sanitize_collection_name(phone)
    try:
        col = client.get_collection(collection_name)
        return col.metadata.get("filename", "Unknown")
    except ValueError:
        return "None"


# ── Delete document ───────────────────────────────────────
def delete_document(phone: str):
    collection_name = _sanitize_collection_name(phone)
    try:
        client.delete_collection(collection_name)
        print(f"[EMB] Deleted doc for {phone}")
    except ValueError:
        pass  # Already deleted or never existed