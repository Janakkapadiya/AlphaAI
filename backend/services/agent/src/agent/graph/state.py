from typing import Literal, TypedDict

# The agents (graph nodes) a prompt can go to.
AgentName = Literal["chat", "search", "coding", "pdf", "ppt", "vision"]
# What the user can pick with the chips: an agent, or "auto" (the router decides).
AgentChoice = Literal["auto", "chat", "search", "coding", "pdf", "ppt", "vision"]


class ChatTurn(TypedDict):
    """One earlier message of the conversation (from Redis memory)."""

    role: Literal["user", "assistant"]
    content: str


class SearchResult(TypedDict):
    """One web page found by the search agent (Tavily)."""

    title: str
    url: str
    content: str  # the relevant snippet of the page


class SearchImage(TypedDict):
    """One image found by the search agent (Tavily)."""

    url: str
    description: str


class Attachment(TypedDict):
    """A file the user attached to this message (already uploaded to S3)."""

    key: str
    name: str
    content_type: str


class DocChunk(TypedDict):
    """A passage from one of the conversation's PDFs, found by the retrieve step (RAG)."""

    file_name: str
    page: int
    text: str


class AgentState(TypedDict, total=False):
    """Data that flows through the graph. Each node returns the keys it changes."""

    prompt: str                   # the user's message
    conversation_id: str          # the chat thread it belongs to
    user_id: str                  # who is asking (from the gateway's x-user-id)
    history: list[ChatTurn]       # earlier messages, oldest first (conversation memory)
    requested_agent: AgentChoice  # the chip the user picked ("auto" = let the router decide)
    attachments: list[Attachment] # files attached to this message (images, PDFs)
    doc_chunks: list[DocChunk]    # set by the retrieve step: relevant passages of the chat's PDFs
    agent: AgentName              # set by the router: the agent that handles the prompt
    limit_reached: bool           # set by the limit step: over the user's limit for that agent

    # set by the search agent, used by the chat agent (search -> chat)
    search_query: str
    search_results: list[SearchResult]
    search_images: list[SearchImage]
    search_error: str             # set if the web search failed

    ai_response: str              # the final answer (the team's aiResponse)
