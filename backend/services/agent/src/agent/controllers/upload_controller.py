"""Uploads (images and PDFs attached in the chat) -> S3, and PDFs -> Qdrant (RAG).

Keys look like: uploads/<user_id>/<random>/<file name>
so every file belongs to one user, and names can't collide or be guessed.
"""

import logging
import re
import uuid

from fastapi import HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from agent.services import storage, vector_store
from agent.services.pdf_text import PdfTextError, extract_pages

logger = logging.getLogger(__name__)

MAX_BYTES = 10 * 1024 * 1024  # 10 MB

# Checked against the file's first bytes, not the name or the browser's
# Content-Type (both are easy to fake).
SIGNATURES: list[tuple[str, bytes, int]] = [
    ("image/png", b"\x89PNG\r\n\x1a\n", 0),
    ("image/jpeg", b"\xff\xd8\xff", 0),
    ("image/gif", b"GIF8", 0),
    ("image/webp", b"WEBP", 8),  # RIFF....WEBP
    ("application/pdf", b"%PDF-", 0),
]


class UploadedFile(BaseModel):
    key: str
    name: str
    content_type: str
    size: int
    url: str  # presigned, valid for 1 hour
    # PDFs only: indexed for questions (RAG)
    pages: int | None = None
    chunks: int | None = None
    note: str | None = None  # why a PDF couldn't be indexed (scanned, protected, ...)


def _detect_type(head: bytes) -> str | None:
    for content_type, magic, offset in SIGNATURES:
        if head[offset : offset + len(magic)] == magic:
            if content_type == "image/webp" and not head.startswith(b"RIFF"):
                continue
            return content_type
    return None


def _safe_name(name: str | None) -> str:
    base = (name or "file").replace("\\", "/").rsplit("/", 1)[-1]
    base = re.sub(r"[^\w.-]+", "-", base).strip(".-") or "file"
    return base[-100:]


def user_prefix(user_id: str) -> str:
    return f"uploads/{user_id}/"


async def upload(file: UploadFile, user_id: str) -> UploadedFile:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file is larger than 10 MB")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "file is empty")

    content_type = _detect_type(data[:16])
    if content_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "only PNG, JPEG, GIF, WebP images and PDF files are allowed"
        )

    name = _safe_name(file.filename)
    key = f"{user_prefix(user_id)}{uuid.uuid4().hex}/{name}"
    await storage.put_file(key, data, content_type)
    result = UploadedFile(
        key=key, name=name, content_type=content_type, size=len(data), url=await storage.presigned_url(key)
    )
    if content_type == "application/pdf":
        await _index_pdf(result, data, user_id)
    return result


async def _index_pdf(result: UploadedFile, data: bytes, user_id: str) -> None:
    """PDF -> text per page -> chunks + embeddings in Qdrant. The file is still
    uploaded if this fails; `note` tells the user why it can't be searched."""
    try:
        pages = await run_in_threadpool(extract_pages, data)
    except PdfTextError as error:
        result.note = f"Can't search this PDF: {error}."
        return
    result.pages = len(pages)
    if not any(pages):
        result.note = "No text found in this PDF (it may be scanned images), so it can't be searched."
        return
    try:
        result.chunks = await vector_store.index_document(user_id, result.key, result.name, pages)
    except vector_store.EmbeddingUnavailable as error:
        logger.warning("indexing %s failed: %s", result.key, error)
        result.note = "The PDF was uploaded, but it can't be searched right now (embeddings unavailable)."
    except Exception:
        logger.exception("indexing %s failed", result.key)
        result.note = "The PDF was uploaded, but indexing it for questions failed."


async def file_url(key: str, user_id: str, download: bool = False) -> str:
    """A fresh presigned link, only for the user's own files
    (their uploads, and images the image agent generated for them)."""
    own = (user_prefix(user_id), f"generated/{user_id}/")
    if not key.startswith(own) or ".." in key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "file not found")
    name = _safe_name(key.rsplit("/", 1)[-1]) if download else None
    return await storage.presigned_url(key, download_name=name)
