from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import DuplicateKeyError

from backend.auth import create_access_token, get_current_user, hash_password, verify_password
from backend.config import get_settings
from backend.database import get_database
from backend.llm import generate_chat_response, generate_grounded_qa_response
from backend.quiz import generate_session_quiz
from backend.rag import build_citations, ingest_pdf_bytes, retrieve_relevant_chunks
from backend.schemas import (
    AuthTokenResponse,
    ChatMessageResponse,
    ChatRequest,
    DocumentUploadResponse,
    McqGenerateRequest,
    McqGenerateResponse,
    SessionCreateRequest,
    SessionResponse,
    SessionUpdateRequest,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

settings = get_settings()
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title=getattr(settings, "app_name", "FolioQA"),
    version="1.0.0",
    description="Full-stack grounded document Q&A, study chat, and session quiz application.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def _current_user_id(current_user: dict) -> str:
    uid = current_user.get("id")
    if uid:
        return str(uid)
    if "_id" in current_user:
        return str(current_user["_id"])
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid user session",
    )


def _parse_object_id(raw_id: str, label: str = "resource") -> ObjectId:
    try:
        return ObjectId(raw_id)
    except (InvalidId, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} ID",
        ) from exc


def _serialize_session(doc: dict) -> SessionResponse:
    return SessionResponse(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        title=doc["title"],
        mode=doc.get("mode", "chatbot"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def _serialize_message(doc: dict) -> ChatMessageResponse:
    return ChatMessageResponse(
        id=str(doc["_id"]),
        session_id=doc["session_id"],
        role=doc["role"],
        content=doc["content"],
        mode=doc.get("mode", "chatbot"),
        citations=doc.get("citations", []),
        abstained=bool(doc.get("abstained", False)),
        created_at=doc["created_at"],
    )


def _get_owned_session_or_404(session_id: str, user_id: str) -> dict:
    oid = _parse_object_id(session_id, "session")
    db = get_database()
    session_doc = db["sessions"].find_one({"_id": oid, "user_id": user_id})
    if not session_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )
    return session_doc


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="frontend/index.html not found",
        )
    return FileResponse(str(index_path))


@app.get("/login", include_in_schema=False)
def serve_login() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="frontend/index.html not found",
        )
    return FileResponse(str(index_path))


@app.get("/api/health")
def health_check() -> dict:
    try:
        get_database().command("ping")
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database_connected": db_ok,
        "model": getattr(settings, "groq_model", "llama-3.3-70b-versatile"),
    }


# ---------------- Auth Endpoints ----------------

@app.post("/api/auth/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(payload: UserRegisterRequest) -> AuthTokenResponse:
    username = payload.username.strip()
    email = payload.email.strip().lower()

    if not username:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username is required",
        )
    if len(payload.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters",
        )

    db = get_database()
    now = datetime.now(timezone.utc)
    user_doc = {
        "username": username,
        "email": email,
        "password_hash": hash_password(payload.password),
        "created_at": now,
    }

    try:
        result = db["users"].insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc

    user_id = str(result.inserted_id)
    token = create_access_token(user_id=user_id, email=user_doc["email"])
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse(
            id=user_id,
            username=user_doc["username"],
            email=user_doc["email"],
            created_at=now,
        ),
    )


@app.post("/api/auth/login", response_model=AuthTokenResponse)
def login_user(payload: UserLoginRequest) -> AuthTokenResponse:
    db = get_database()
    email = payload.email.strip().lower()
    user_doc = db["users"].find_one({"email": email})
    if not user_doc or not verify_password(payload.password, user_doc["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user_id = str(user_doc["_id"])
    token = create_access_token(user_id=user_id, email=user_doc["email"])
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse(
            id=user_id,
            username=user_doc["username"],
            email=user_doc["email"],
            created_at=user_doc["created_at"],
        ),
    )


@app.get("/api/auth/me", response_model=UserResponse)
def get_me(current_user: dict = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=_current_user_id(current_user),
        username=current_user.get("username", ""),
        email=current_user.get("email", ""),
        created_at=current_user.get("created_at") or datetime.now(timezone.utc),
    )


# ---------------- Session Endpoints ----------------

@app.get("/api/sessions", response_model=list[SessionResponse])
def list_sessions(current_user: dict = Depends(get_current_user)) -> list[SessionResponse]:
    user_id = _current_user_id(current_user)
    db = get_database()
    cursor = db["sessions"].find({"user_id": user_id}).sort("updated_at", -1)
    return [_serialize_session(doc) for doc in cursor]


@app.post("/api/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    current_user: dict = Depends(get_current_user),
) -> SessionResponse:
    user_id = _current_user_id(current_user)
    title = payload.title.strip() or "New Chat"
    mode = payload.mode if payload.mode in {"chatbot", "qa"} else "chatbot"
    now = datetime.now(timezone.utc)

    session_doc = {
        "user_id": user_id,
        "title": title,
        "mode": mode,
        "created_at": now,
        "updated_at": now,
    }
    db = get_database()
    result = db["sessions"].insert_one(session_doc)
    session_doc["_id"] = result.inserted_id
    return _serialize_session(session_doc)


@app.patch("/api/sessions/{session_id}", response_model=SessionResponse)
def update_session(
    session_id: str,
    payload: SessionUpdateRequest,
    current_user: dict = Depends(get_current_user),
) -> SessionResponse:
    user_id = _current_user_id(current_user)
    session_doc = _get_owned_session_or_404(session_id, user_id)
    updates: dict = {"updated_at": datetime.now(timezone.utc)}

    if payload.title is not None and payload.title.strip():
        updates["title"] = payload.title.strip()
    if payload.mode is not None and payload.mode in {"chatbot", "qa"}:
        updates["mode"] = payload.mode

    db = get_database()
    db["sessions"].update_one({"_id": session_doc["_id"]}, {"$set": updates})
    refreshed = db["sessions"].find_one({"_id": session_doc["_id"]})
    return _serialize_session(refreshed)


@app.delete("/api/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: str,
    current_user: dict = Depends(get_current_user),
) -> None:
    user_id = _current_user_id(current_user)
    session_doc = _get_owned_session_or_404(session_id, user_id)
    db = get_database()
    db["messages"].delete_many({"session_id": session_id})
    db["documents"].delete_many({"session_id": session_id})
    db["sessions"].delete_one({"_id": session_doc["_id"]})


# ---------------- Document Endpoints ----------------

@app.post("/api/documents/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    session_id: str = Form(...),
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
) -> DocumentUploadResponse:
    user_id = _current_user_id(current_user)
    _get_owned_session_or_404(session_id, user_id)

    filename = (file.filename or "document.pdf").strip()
    is_pdf = filename.lower().endswith(".pdf") or file.content_type == "application/pdf"
    if not is_pdf:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are supported",
        )

    file_bytes = await file.read()
    max_bytes = getattr(settings, "max_upload_size_mb", 15) * 1024 * 1024
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty",
        )
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF exceeds maximum size of {getattr(settings, 'max_upload_size_mb', 15)} MB",
        )

    try:
        stored = ingest_pdf_bytes(session_id=session_id, doc_name=filename, file_bytes=file_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    db = get_database()
    db["sessions"].update_one(
        {"_id": ObjectId(session_id)},
        {"$set": {"updated_at": datetime.now(timezone.utc)}},
    )

    return DocumentUploadResponse(
        id=stored["id"],
        session_id=stored["session_id"],
        doc_name=stored["doc_name"],
        page_count=stored["page_count"],
        chunk_count=stored["chunk_count"],
        uploaded_at=stored["uploaded_at"],
    )


@app.get("/api/documents/{session_id}", response_model=list[DocumentUploadResponse])
def list_session_documents(
    session_id: str,
    current_user: dict = Depends(get_current_user),
) -> list[DocumentUploadResponse]:
    user_id = _current_user_id(current_user)
    _get_owned_session_or_404(session_id, user_id)
    db = get_database()
    cursor = db["documents"].find({"session_id": session_id}).sort("uploaded_at", -1)
    return [
        DocumentUploadResponse(
            id=str(doc["_id"]),
            session_id=doc["session_id"],
            doc_name=doc["doc_name"],
            page_count=doc["page_count"],
            chunk_count=doc.get("chunk_count", len(doc.get("chunks", []))),
            uploaded_at=doc["uploaded_at"],
        )
        for doc in cursor
    ]


# ---------------- Chat & RAG Q&A Endpoints ----------------

@app.get("/api/sessions/{session_id}/messages", response_model=list[ChatMessageResponse])
def get_session_messages(
    session_id: str,
    current_user: dict = Depends(get_current_user),
) -> list[ChatMessageResponse]:
    user_id = _current_user_id(current_user)
    _get_owned_session_or_404(session_id, user_id)
    db = get_database()
    cursor = db["messages"].find({"session_id": session_id}).sort("created_at", 1)
    return [_serialize_message(doc) for doc in cursor]


@app.post("/api/chat", response_model=ChatMessageResponse)
def send_chat_message(
    payload: ChatRequest,
    current_user: dict = Depends(get_current_user),
) -> ChatMessageResponse:
    user_id = _current_user_id(current_user)
    session_doc = _get_owned_session_or_404(payload.session_id, user_id)
    message_text = payload.message.strip()
    if not message_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message cannot be empty",
        )

    mode = payload.mode if payload.mode in {"chatbot", "qa"} else session_doc.get("mode", "chatbot")
    db = get_database()
    now = datetime.now(timezone.utc)

    prior_cursor = db["messages"].find({"session_id": payload.session_id}).sort("created_at", 1)
    history_pairs = [
        {"role": m["role"], "content": m["content"]}
        for m in prior_cursor
        if m.get("role") in {"user", "assistant"}
    ]

    user_msg_doc = {
        "session_id": payload.session_id,
        "role": "user",
        "content": message_text,
        "mode": mode,
        "citations": [],
        "abstained": False,
        "created_at": now,
    }
    db["messages"].insert_one(user_msg_doc)

    citations_payload: list[dict] = []
    abstained = False
    try:
        if mode == "qa":
            chunks = retrieve_relevant_chunks(session_id=payload.session_id, query=message_text, top_k=5)
            answer_text, abstained = generate_grounded_qa_response(
                user_message=message_text,
                context_blocks=chunks,
                history=history_pairs,
            )
            if not abstained:
                citations_payload = [c.model_dump() for c in build_citations(chunks)]
        else:
            answer_text = generate_chat_response(
                user_message=message_text,
                history=history_pairs,
            )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"LLM generation failed: {exc}",
        ) from exc

    reply_now = datetime.now(timezone.utc)
    assistant_msg_doc = {
        "session_id": payload.session_id,
        "role": "assistant",
        "content": answer_text,
        "mode": mode,
        "citations": citations_payload,
        "abstained": abstained,
        "created_at": reply_now,
    }
    inserted = db["messages"].insert_one(assistant_msg_doc)
    assistant_msg_doc["_id"] = inserted.inserted_id

    db["sessions"].update_one(
        {"_id": session_doc["_id"]},
        {"$set": {"mode": mode, "updated_at": reply_now}},
    )

    return _serialize_message(assistant_msg_doc)


# ---------------- Quiz Generation Endpoint ----------------

@app.post("/api/quiz/generate", response_model=McqGenerateResponse)
def generate_quiz(
    payload: McqGenerateRequest,
    current_user: dict = Depends(get_current_user),
) -> McqGenerateResponse:
    user_id = _current_user_id(current_user)
    _get_owned_session_or_404(payload.session_id, user_id)

    try:
        questions = generate_session_quiz(
            session_id=payload.session_id,
            topic=payload.topic,
            num_questions=payload.num_questions,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Quiz generation failed: {exc}",
        ) from exc

    return McqGenerateResponse(
        session_id=payload.session_id,
        questions=questions,
    )