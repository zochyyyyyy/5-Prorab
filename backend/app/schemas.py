"""Pydantic models for all request/response bodies (see CONTRACT.md)."""

from typing import Literal

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error: str


class HealthResponse(BaseModel):
    status: str = "ok"
    model: str


class DocumentInfo(BaseModel):
    id: str
    name: str
    size: int
    chars: int


class DocumentList(BaseModel):
    documents: list[DocumentInfo]


class AnalyzeRequest(BaseModel):
    task: str = Field(min_length=1)
    document_ids: list[str] = Field(default_factory=list)


class ExtractedField(BaseModel):
    name: str
    value: str
    source: str | None = None
    confidence: float = Field(default=0.5, ge=0, le=1)


class MissingItem(BaseModel):
    name: str
    reason: str = ""
    question: str = ""


class Source(BaseModel):
    document_id: str
    quote: str


class AnalyzeResponse(BaseModel):
    result: str
    fields: list[ExtractedField] = Field(default_factory=list)
    missing: list[MissingItem] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    document_ids: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    reply: str
