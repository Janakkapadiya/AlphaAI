"""RAG storage: chunks of uploaded PDFs + their embeddings in Qdrant.

- Embeddings come from Gemini (gemini-embedding-001, 768 dimensions) through
  LangChain's GoogleGenerativeAIEmbeddings: PDF chunks are embedded as
  RETRIEVAL_DOCUMENT and questions as RETRIEVAL_QUERY, which
  Gemini tunes for search. Qdrant's cosine distance normalizes the vectors, which
  gemini-embedding-001 needs below 3072 dimensions.
- Every chunk carries user_id, file_key and (once the PDF is sent in a chat)
  conversation_id, and every search filters on them, so a user only ever
  searches their own documents in the current conversation.
"""

import asyncio
import logging
import uuid
from dataclasses import dataclass
from functools import lru_cache

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_google_genai._common import GoogleGenerativeAIError
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import AsyncQdrantClient, models

from agent.config import settings

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1000  # characters
CHUNK_OVERLAP = 150  # so a sentence cut at a boundary is still found
BATCH = 50  # texts per embedding request
RETRIES = 5  # on rate limits (free tier) and temporary server errors

_splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
_client: AsyncQdrantClient | None = None


class EmbeddingUnavailable(Exception):
    """Gemini embeddings can't be used (no key, or the API refused)."""


@dataclass
class Chunk:
    file_name: str
    page: int
    text: str
    score: float


@lru_cache
def _embeddings() -> GoogleGenerativeAIEmbeddings:
    """LangChain's Gemini embeddings (the team's GoogleGenerativeAIEmbeddings)."""
    key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
    if not key:
        raise EmbeddingUnavailable("GEMINI_API_KEY is not set")
    return GoogleGenerativeAIEmbeddings(model=f"models/{settings.embedding_model}", google_api_key=key)


def _status(error: Exception) -> int | None:
    """HTTP status of the Google error wrapped inside LangChain's error."""
    cause = error.__cause__
    return getattr(cause, "code", None) or getattr(cause, "status_code", None)


async def _with_retries(call):
    """Run an embedding call, retrying on rate limits (free tier) and server errors."""
    for attempt in range(RETRIES):
        try:
            return await call()
        except GoogleGenerativeAIError as error:
            status = _status(error)
            retryable = status == 429 or (isinstance(status, int) and status >= 500)
            if not retryable or attempt == RETRIES - 1:
                raise EmbeddingUnavailable(f"Gemini embeddings failed: {error}") from error
            wait = 2**attempt * 2  # 2, 4, 8, 16 s
            logger.warning("Gemini embeddings %s, retrying in %ss", status, wait)
            await asyncio.sleep(wait)
    raise EmbeddingUnavailable("Gemini embeddings failed")


async def _embed_documents(texts: list[str]) -> list[list[float]]:
    return await _with_retries(
        lambda: _embeddings().aembed_documents(
            texts, task_type="RETRIEVAL_DOCUMENT", output_dimensionality=settings.embedding_dimensions
        )
    )


async def _embed_query(text: str) -> list[float]:
    return await _with_retries(
        lambda: _embeddings().aembed_query(
            text, task_type="RETRIEVAL_QUERY", output_dimensionality=settings.embedding_dimensions
        )
    )


def _qdrant() -> AsyncQdrantClient:
    global _client
    if _client is None:
        key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        _client = AsyncQdrantClient(url=settings.qdrant_url, api_key=key or None)
    return _client


async def _create_collection(name: str) -> None:
    client = _qdrant()
    await client.create_collection(
        name,
        vectors_config=models.VectorParams(size=settings.embedding_dimensions, distance=models.Distance.COSINE),
    )
    for field in ("user_id", "file_key", "conversation_id"):
        await client.create_payload_index(name, field, field_schema=models.PayloadSchemaType.KEYWORD)
    logger.info("created Qdrant collection %s (%s dims)", name, settings.embedding_dimensions)


async def init() -> None:
    """Called at startup: make sure the collection exists with the right vector size."""
    if not (settings.gemini_api_key and settings.gemini_api_key.get_secret_value()):
        logger.warning("GEMINI_API_KEY is not set: PDF upload indexing and questions (RAG) won't work")
    client = _qdrant()
    name = settings.qdrant_collection
    if not await client.collection_exists(name):
        await _create_collection(name)
    else:
        info = await client.get_collection(name)
        size = info.config.params.vectors.size
        if size != settings.embedding_dimensions:
            # Vectors from another embedding model can't be mixed with Gemini's.
            # Only rebuild automatically when nothing is stored in it.
            if (await client.count(name)).count == 0:
                await client.delete_collection(name)
                await _create_collection(name)
                logger.info("rebuilt empty collection %s: %s -> %s dims", name, size, settings.embedding_dimensions)
            else:
                raise RuntimeError(
                    f"Qdrant collection {name} has {size}-dim vectors from another embedding model, but "
                    f"{settings.embedding_model} makes {settings.embedding_dimensions}. Delete the collection "
                    "(the PDFs then need uploading again) or set QDRANT_COLLECTION to a new name."
                )
    print(f"connected to Qdrant: {name} ({settings.embedding_model}, {settings.embedding_dimensions} dims)")


async def close() -> None:
    if _client is not None:
        await _client.close()


async def index_document(user_id: str, file_key: str, file_name: str, pages: list[str]) -> int:
    """Split the pages into chunks, embed them and store them. Returns the chunk count."""
    records: list[tuple[int, int, str]] = []  # (page, chunk index, text)
    for page_number, text in enumerate(pages, start=1):
        for i, chunk in enumerate(_splitter.split_text(text)):
            if chunk.strip():
                records.append((page_number, i, chunk))
    if not records:
        return 0

    for start in range(0, len(records), BATCH):
        batch = records[start : start + BATCH]
        vectors = await _embed_documents([text for _, _, text in batch])
        await _qdrant().upsert(
            settings.qdrant_collection,
            points=[
                models.PointStruct(
                    id=str(uuid.uuid4()),
                    vector=vector,
                    payload={
                        "user_id": user_id,
                        "file_key": file_key,
                        "file_name": file_name,
                        "page": page,
                        "chunk": index,
                        "text": text,
                    },
                )
                for (page, index, text), vector in zip(batch, vectors)
            ],
        )
    return len(records)


def _owned(user_id: str, *conditions: models.FieldCondition) -> models.Filter:
    return models.Filter(
        must=[models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id)), *conditions]
    )


async def attach_to_conversation(user_id: str, file_keys: list[str], conversation_id: str) -> None:
    """Mark the user's uploaded PDFs as belonging to this conversation."""
    if not file_keys:
        return
    await _qdrant().set_payload(
        settings.qdrant_collection,
        payload={"conversation_id": conversation_id},
        points=_owned(user_id, models.FieldCondition(key="file_key", match=models.MatchAny(any=file_keys))),
    )


async def search(user_id: str, conversation_id: str, query: str, limit: int = 6) -> list[Chunk]:
    """The chunks of this conversation's PDFs most relevant to the question."""
    vector = await _embed_query(query)
    result = await _qdrant().query_points(
        settings.qdrant_collection,
        query=vector,
        query_filter=_owned(
            user_id, models.FieldCondition(key="conversation_id", match=models.MatchValue(value=conversation_id))
        ),
        limit=limit,
        with_payload=True,
    )
    return [
        Chunk(file_name=p.payload["file_name"], page=p.payload["page"], text=p.payload["text"], score=p.score)
        for p in result.points
    ]


async def first_chunks(user_id: str, file_keys: list[str], limit: int = 8) -> list[Chunk]:
    """The opening passages of these PDFs, in reading order. Used when a PDF has
    just been attached: "summarize this" doesn't match any particular passage."""
    if not file_keys:
        return []
    points, _ = await _qdrant().scroll(
        settings.qdrant_collection,
        scroll_filter=_owned(user_id, models.FieldCondition(key="file_key", match=models.MatchAny(any=file_keys))),
        limit=200,
        with_payload=True,
    )
    points.sort(key=lambda p: (p.payload["file_key"], p.payload["page"], p.payload["chunk"]))
    per_file = max(1, limit // len(file_keys))
    picked, counts = [], {}
    for p in points:
        key = p.payload["file_key"]
        if counts.get(key, 0) < per_file:
            counts[key] = counts.get(key, 0) + 1
            picked.append(Chunk(file_name=p.payload["file_name"], page=p.payload["page"], text=p.payload["text"], score=1.0))
    return picked


async def delete_document(user_id: str, file_key: str) -> None:
    await _qdrant().delete(
        settings.qdrant_collection,
        points_selector=_owned(user_id, models.FieldCondition(key="file_key", match=models.MatchValue(value=file_key))),
    )
