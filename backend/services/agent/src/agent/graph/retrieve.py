"""Retrieve step (RAG): the first node of the graph.

Finds the passages of this conversation's PDFs that are most relevant to the
prompt, so any agent can answer from the user's documents. Does nothing for
conversations without PDFs, and never fails the request (RAG is optional).
"""

import logging

from agent.graph.state import AgentState, DocChunk
from agent.services import vector_store

logger = logging.getLogger(__name__)

TOP_K = 6
MAX_CHUNKS = 10


async def retrieve(state: AgentState) -> dict:
    user_id, conversation_id = state.get("user_id"), state.get("conversation_id")
    if not user_id or not conversation_id:
        return {"doc_chunks": []}
    new_pdfs = [a["key"] for a in state.get("attachments", []) if a["content_type"] == "application/pdf"]
    try:
        found = await vector_store.search(user_id, conversation_id, state["prompt"], limit=TOP_K)
        if new_pdfs:  # just attached: also the beginning of the document(s)
            found = await vector_store.first_chunks(user_id, new_pdfs) + found
    except Exception:
        logger.exception("retrieval failed, answering without documents")
        return {"doc_chunks": []}

    chunks: list[DocChunk] = []
    seen: set[tuple[str, int, str]] = set()
    for c in found:
        if (c.file_name, c.page, c.text) not in seen:
            seen.add((c.file_name, c.page, c.text))
            chunks.append({"file_name": c.file_name, "page": c.page, "text": c.text})
    return {"doc_chunks": chunks[:MAX_CHUNKS]}
