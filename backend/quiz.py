import json
import re
from pydantic import ValidationError
from backend.config import get_settings
from backend.database import get_database
from backend.llm import get_groq_client
from backend.rag import retrieve_relevant_chunks
from backend.schemas import McqQuestion

QUIZ_SYSTEM_PROMPT = """You are FolioQA's Study Quiz Generator. Create clear, accurate multiple-choice questions strictly from the provided document excerpts.

Rules:
- Ground every question, answer, and explanation in the supplied document excerpts only. Do not invent facts outside the text.
- Each question must have exactly 4 distinct options and a single unambiguous correct_index (0, 1, 2, or 3).
- Provide a concise, clear explanation referencing why the correct option is right based on the source text.
- Include source_doc and source_page matching the excerpt used.
- Return ONLY valid JSON matching this structure:
  {"questions": [{"question": "...", "options": ["...", "...", "...", "..."], "correct_index": 0, "explanation": "...", "source_doc": "...", "source_page": 1}]}
"""


def _extract_json_payload(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fenced:
        cleaned = fenced.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _get_session_chunks_for_quiz(session_id: str, topic: str | None = None, limit: int = 8) -> list[dict]:
    db = get_database()
    docs = list(db["documents"].find({"session_id": session_id}).sort("uploaded_at", -1))
    if not docs:
        return []

    if topic and topic.strip():
        matched = retrieve_relevant_chunks(session_id=session_id, query=topic.strip(), top_k=limit)
        if matched:
            return matched

    gathered: list[dict] = []
    for doc in docs:
        for chunk in doc.get("chunks", []):
            gathered.append(
                {
                    "doc_name": doc["doc_name"],
                    "page": chunk["page"],
                    "text": chunk["text"],
                }
            )
            if len(gathered) >= limit:
                return gathered
    return gathered


def generate_session_quiz(
    session_id: str,
    topic: str | None = None,
    num_questions: int = 5,
) -> list[McqQuestion]:
    chunks = _get_session_chunks_for_quiz(session_id=session_id, topic=topic, limit=8)
    if not chunks:
        raise ValueError("No document chunks found for this session. Upload a PDF first.")

    context_text = "\n\n---\n\n".join(
        f"Document: {c['doc_name']} | Page: {c['page']}\nExcerpt:\n{c['text']}"
        for c in chunks
    )

    topic_line = f"Focus Topic: {topic.strip()}\n" if topic and topic.strip() else ""
    user_prompt = (
        f"Generate {num_questions} multiple-choice questions.\n"
        f"{topic_line}"
        f"Source Excerpts:\n\n{context_text}"
    )

    settings = get_settings()
    client = get_groq_client()

    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": QUIZ_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.3,
        max_tokens=2000,
    )
    raw_content = completion.choices[0].message.content or "{}"
    payload = _extract_json_payload(raw_content)
    raw_questions = payload.get("questions", [])

    validated: list[McqQuestion] = []
    for item in raw_questions:
        try:
            validated.append(McqQuestion.model_validate(item))
        except ValidationError:
            continue

    if not validated:
        raise ValueError("Could not generate valid quiz questions from the retrieved excerpts.")

    return validated[:num_questions]