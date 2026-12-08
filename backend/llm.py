from groq import Groq
from backend.config import get_settings

CHATBOT_SYSTEM_PROMPT = """You are FolioQA, a clear, thoughtful, and practical study and engineering collaborator.

How to write responses:
- Lead directly with the core answer or mental model—skip filler openings.
- Keep paragraphs short (2 to 4 lines) so explanations stay easy to read.
- Use clear section headings (###), numbered steps for sequences, and bullet points for comparisons or takeaways.
- Bold key terms for quick scanning and include a concise, concrete example when it clarifies the concept.
- Keep code snippets clean and focused on the main idea.
"""

DOCUMENT_QA_SYSTEM_PROMPT = """You are FolioQA's Document Q&A Assistant. Answer strictly using ONLY the provided document excerpts.

Rules:
1. Rely solely on facts stated in the retrieved excerpts. Do not bring in outside knowledge or guess missing details.
2. Write a clear, well-organized answer using headings or bullet points when helpful, citing sources inline as [Document Name, Page X].
3. If the excerpts do not contain enough information to answer reliably, respond clearly with:
   "I cannot find enough information in the uploaded documents to answer this question."
   Briefly note what related topics appear in the excerpts without fabricating an answer.
"""


def get_groq_client() -> Groq:
    settings = get_settings()
    return Groq(api_key=settings.groq_api_key)


def generate_chat_response(
    user_message: str,
    history: list[dict[str, str]] | None = None,
    temperature: float = 0.35,
) -> str:
    settings = get_settings()
    client = get_groq_client()

    messages: list[dict[str, str]] = [{"role": "system", "content": CHATBOT_SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-10:])
    messages.append({"role": "user", "content": user_message})

    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=messages,
        temperature=temperature,
        max_tokens=1200,
    )
    return (completion.choices[0].message.content or "").strip()


def generate_grounded_qa_response(
    user_message: str,
    context_blocks: list[dict],
    history: list[dict[str, str]] | None = None,
) -> tuple[str, bool]:
    if not context_blocks:
        return (
            "I cannot find enough information in the uploaded documents to answer this question. "
            "Please upload a relevant PDF or ask about topics covered in your session documents.",
            True,
        )

    formatted_context = "\n\n---\n\n".join(
        f"Source: {item['doc_name']} | Page: {item['page']}\nContent:\n{item['text']}"
        for item in context_blocks
    )

    settings = get_settings()
    client = get_groq_client()

    messages: list[dict[str, str]] = [{"role": "system", "content": DOCUMENT_QA_SYSTEM_PROMPT}]
    if history:
        messages.extend(history[-6:])

    user_prompt = (
        f"Retrieved Document Excerpts:\n\n{formatted_context}\n\n"
        f"User Question: {user_message}"
    )
    messages.append({"role": "user", "content": user_prompt})

    completion = client.chat.completions.create(
        model=settings.groq_model,
        messages=messages,
        temperature=0.2,
        max_tokens=1400,
    )
    answer = (completion.choices[0].message.content or "").strip()
    abstained = "cannot find enough information in the uploaded documents" in answer.lower()
    return answer, abstained