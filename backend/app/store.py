"""In-memory document store with text extraction (pdf, docx, txt, md)."""

import io
import itertools
import threading
from dataclasses import dataclass
from pathlib import Path

from app.errors import ApiError

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
MAX_FILE_BYTES = 20 * 1024 * 1024


@dataclass
class Document:
    id: str
    name: str
    size: int
    text: str

    @property
    def chars(self) -> int:
        return len(self.text)


def extract_text(name: str, data: bytes) -> str:
    ext = Path(name).suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
        if ext == ".docx":
            from docx import Document as DocxDocument

            doc = DocxDocument(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text for cell in row.cells))
            return "\n".join(parts).strip()
        if ext in {".txt", ".md"}:
            return data.decode("utf-8", errors="replace").lstrip("﻿").strip()
    except Exception as exc:  # corrupted file etc.
        raise ApiError(422, f"could not read '{name}': {exc}") from exc
    raise ApiError(415, f"unsupported file type '{ext or name}' (allowed: pdf, docx, txt, md)")


class DocumentStore:
    def __init__(self) -> None:
        self._docs: dict[str, Document] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def add(self, name: str, data: bytes) -> Document:
        if len(data) > MAX_FILE_BYTES:
            raise ApiError(413, f"file '{name}' is too large (max 20 MB)")
        text = extract_text(name, data)
        with self._lock:
            doc = Document(id=f"doc_{next(self._ids)}", name=name, size=len(data), text=text)
            self._docs[doc.id] = doc
        return doc

    def all(self) -> list[Document]:
        return list(self._docs.values())

    def get_many(self, ids: list[str]) -> list[Document]:
        """Return docs for ids; empty ids means all documents. Unknown id -> 404."""
        if not ids:
            return self.all()
        missing = [i for i in ids if i not in self._docs]
        if missing:
            raise ApiError(404, f"document not found: {', '.join(missing)}")
        return [self._docs[i] for i in ids]

    def delete(self, doc_id: str) -> None:
        with self._lock:
            if self._docs.pop(doc_id, None) is None:
                raise ApiError(404, f"document not found: {doc_id}")


store = DocumentStore()
