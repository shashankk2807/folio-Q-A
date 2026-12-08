from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class UserResponse(BaseModel):
    id: str
    username: str
    email: EmailStr
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class SessionCreateRequest(BaseModel):
    title: str = Field(default="New Study Session", min_length=1, max_length=120)
    mode: Literal["chatbot", "qa"] = "chatbot"


class SessionUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    mode: Optional[Literal["chatbot", "qa"]] = None


class SessionResponse(BaseModel):
    id: str
    user_id: str
    title: str
    mode: Literal["chatbot", "qa"]
    created_at: datetime
    updated_at: datetime


class Citation(BaseModel):
    doc_name: str = Field(..., min_length=1)
    page: int = Field(..., ge=1)
    excerpt: str = Field(..., min_length=1, max_length=600)


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1, max_length=8000)
    mode: Literal["chatbot", "qa"] = "chatbot"


class ChatMessageResponse(BaseModel):
    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    mode: Literal["chatbot", "qa"]
    citations: list[Citation] = Field(default_factory=list)
    abstained: bool = False
    created_at: datetime


class DocumentUploadResponse(BaseModel):
    id: str
    session_id: str
    doc_name: str
    page_count: int
    chunk_count: int
    uploaded_at: datetime


class McqQuestion(BaseModel):
    question: str
    options: list[str] = Field(..., min_length=4, max_length=4)
    correct_index: int = Field(..., ge=0, le=3)
    explanation: str
    source_doc: Optional[str] = None
    source_page: Optional[int] = Field(default=None, ge=1)


class McqGenerateRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    topic: Optional[str] = Field(default=None, max_length=200)
    num_questions: int = Field(default=5, ge=1, le=10)


class McqGenerateResponse(BaseModel):
    session_id: str
    questions: list[McqQuestion]


class EvaluationSample(BaseModel):
    sample_id: str
    category: Literal["grounded_qa", "unanswerable_abstention", "mcq_generation", "general_chat"]
    prompt: str
    expected_behavior: str
    has_supporting_context: bool = True