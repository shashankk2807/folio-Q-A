import re
from datetime import datetime, timezone
import fitz  # PyMuPDF
from backend.database import get_database
from backend.schemas import Citation

STOPWORDS = {
    "the", "is", "at", "which", "on", "a", "an", "and", "or", "for", "to",
    "in", "of", "with", "as", "by", "that", "this", "it", "from", "are",
    "was", "were", "be", "been", "what", "how", "why", "when", "where", "who",
}


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        chunks.append(cleaned[start:end])
        if end == len(cleaned):
            break
        start = max(0, end - overlap)
    return chunks


def ingest_pdf_bytes(session_id: str, doc_name: str, file_bytes: bytes) -> dict:
    pdf = fitz.open(stream=file_bytes, filetype="pdf")
    page_count = len(pdf)
    chunks_payload: list[dict] = []

    for page_idx in range(page_count):
        page_text = pdf[page_idx].get_text("text") or ""
        for chunk in chunk_text(page_text):
            chunks_payload.append(
                {
                    "page": page_idx + 1,
                    "text": chunk,
                    "tokens": tokenize(chunk),
                }
            )
    pdf.close()

    if not chunks_payload:
        raise ValueError("No readable text could be extracted from this PDF.")

    now = datetime.now(timezone.utc)
    doc_record = {
        "session_id": session_id,
        "doc_name": doc_name,
        "page_count": page_count,
        "chunk_count": len(chunks_payload),
        "chunks": chunks_payload,
        "uploaded_at": now,
    }
    db = get_database()
    result = db["documents"].insert_one(doc_record)
    return {
        "id": str(result.inserted_id),
        "session_id": session_id,
        "doc_name": doc_name,
        "page_count": page_count,
        "chunk_count": len(chunks_payload),
        "uploaded_at": now,
    }


def retrieve_relevant_chunks(session_id: str, query: str, top_k: int = 5) -> list[dict]:
    db = get_database()
    docs = list(db["documents"].find({"session_id": session_id}).sort("uploaded_at", -1))
    if not docs:
        return []

    query_tokens = set(tokenize(query))
    scored: list[tuple[float, dict]] = []
    fallback_chunks: list[dict] = []

    for doc in docs:
        doc_name = doc["doc_name"]
        for chunk in doc.get("chunks", []):
            chunk_text_val = chunk.get("text", "")
            if not chunk_text_val:
                continue
            item = {
                "doc_name": doc_name,
                "page": chunk["page"],
                "text": chunk_text_val,
            }
            fallback_chunks.append(item)

            chunk_tokens = chunk.get("tokens", [])
            if not chunk_tokens:
                continue
            overlap = sum(1 for tok in chunk_tokens if tok in query_tokens)
            score = overlap / (len(chunk_tokens) ** 0.35)
            scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    matched = [item for score, item in scored if score > 0][:top_k]
    if matched:
        return matched
    return fallback_chunks[:top_k]


def build_citations(chunks: list[dict]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[tuple[str, int]] = set()
    for item in chunks:
        key = (item["doc_name"], item["page"])
        if key in seen:
            continue
        seen.add(key)
        excerpt = item["text"][:260].strip()
        if len(item["text"]) > 260:
            excerpt += "..."
        citations.append(
            Citation(
                doc_name=item["doc_name"],
                page=item["page"],
                excerpt=excerpt,
            )
        )
    return citations