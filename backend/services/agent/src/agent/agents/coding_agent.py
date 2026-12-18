"""Coding agent (OpenRouter, deepseek/deepseek-chat, maxTokens 8000). Two modes:

- website: the team's "generate the requested project" prompt. The model returns
  {summary, files: [{name, content}]} through structured output, and we save it
  as markdown with one fenced block per file (```html index.html), so history,
  memory and a page refresh all keep working. The frontend groups those blocks
  into one multi-file artifact with a live preview.
- code: everything else (functions, scripts, fixes): a short explanation plus
  complete code in fenced blocks.
"""

import logging
import posixpath
import re
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from agent.config import get_model, get_structured_model
from agent.graph.state import AgentState
from agent.memory import chat_memory

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- mode

MODE_PROMPT = """Classify the user's latest coding request.
- "website": they want a web page, website, landing page, portfolio, web app or UI
  demo built (or changes to one built earlier in this conversation).
- "code": anything else: functions, scripts, algorithms, backend/API code, fixing or
  explaining code, SQL, CLI tools, questions about programming."""


class CodingMode(BaseModel):
    mode: Literal["website", "code"] = Field(description="What kind of answer to produce")


async def _mode(state: AgentState) -> str:
    recent = state.get("history", [])[-4:]
    recap = "\n".join(f"{m['role']}: {m['content'][:300]}" for m in recent)
    text = f"Conversation:\n{recap}\n\nLatest request: {state['prompt']}" if recap else state["prompt"]
    try:
        result = await get_structured_model("router", CodingMode).ainvoke(
            [SystemMessage(MODE_PROMPT), HumanMessage(text)]
        )
        return result.mode
    except Exception:
        logger.exception("coding mode classification failed, using code mode")
        return "code"


# ---------------------------------------------------------------- website mode

# The team's prompt ("OmniAI" -> AlphaAI). The JSON shape is enforced by
# structured output, so the "return only JSON" rules aren't needed here.
WEBSITE_PROMPT = """You are AlphaAI Coding Agent.

Generate the requested project.

Default stack:
- HTML
- CSS
- JavaScript

Use React / Next.js / Vue ONLY if explicitly requested.

Rules:
- Responsive
- Modern UI
- CSS Variables
- Flexbox/Grid
- Smooth Scroll
- Hover Effects
- Beautiful spacing
- Single page unless user asks otherwise.
- Default files: index.html, style.css, script.js. index.html must link them with
  <link rel="stylesheet" href="style.css"> and <script src="script.js"></script>.
- Every file must be complete. Never write "..." or "rest of the code".
- If the user asks to change a project from earlier in the conversation, return the
  complete updated files.

IMAGES
- Always use real Unsplash images (https://images.unsplash.com/...). Never use placeholders.
- Only use Unsplash photo URLs you are confident exist (well-known photos).
- Always add size parameters so pages load fast:
  ?auto=format&fit=crop&w=1600&q=80 for hero/background images, w=800 for cards.
- Every element with a background image must also have a solid background-color
  that keeps its text readable if the image fails to load.

In `summary`, describe what you built in one or two sentences."""


class ProjectFile(BaseModel):
    name: str = Field(description="File name, e.g. index.html, style.css, script.js")
    content: str = Field(description="The complete file content")


class WebProject(BaseModel):
    summary: str = Field(description="One or two sentences about what was built")
    files: list[ProjectFile] = Field(description="All files of the project")


FENCE_LANGUAGES = {
    "html": "html", "htm": "html", "css": "css", "js": "javascript", "mjs": "javascript",
    "jsx": "jsx", "ts": "typescript", "tsx": "tsx", "json": "json", "md": "markdown",
    "svg": "xml", "vue": "html",
}


def _safe_name(name: str, used: set[str]) -> str:
    """A plain file name (no folders, no spaces), unique within the project."""
    base = re.sub(r"[^\w.-]", "-", posixpath.basename(name.strip().replace("\\", "/"))) or "file.txt"
    candidate, n = base, 2
    while candidate in used:
        stem, dot, ext = base.rpartition(".")
        candidate = f"{stem or base}-{n}{dot}{ext}" if dot else f"{base}-{n}"
        n += 1
    used.add(candidate)
    return candidate


def _project_markdown(project: WebProject) -> str:
    """Summary + one fenced block per file, file name in the info string."""
    used: set[str] = set()
    parts = [project.summary.strip()]
    for file in project.files:
        name = _safe_name(file.name, used)
        language = FENCE_LANGUAGES.get(name.rsplit(".", 1)[-1].lower(), "")
        content = file.content.strip("\n")
        # a fence longer than any backtick run inside, so the file can't close it
        longest = max((len(run) for run in re.findall(r"`+", content)), default=0)
        fence = "`" * max(3, longest + 1)
        parts.append(f"{fence}{language} {name}\n{content}\n{fence}")
    return "\n\n".join(parts)


async def _website(state: AgentState) -> str | None:
    """The project as markdown, or None if the model didn't return usable files."""
    llm = get_structured_model("coding", WebProject)
    try:
        project = await llm.ainvoke(
            [
                SystemMessage(WEBSITE_PROMPT),
                *chat_memory.to_langchain(state.get("history", [])),
                HumanMessage(state["prompt"]),
            ]
        )
    except Exception:
        logger.exception("website generation failed")
        return None
    if not project or not project.files or not any(f.content.strip() for f in project.files):
        return None
    project.files = [f for f in project.files if f.content.strip()]
    return _project_markdown(project)


# ---------------------------------------------------------------- code mode

CODE_PROMPT = """You are AlphaAI's coding assistant, an expert software engineer.

How to answer:
- Start with one or two sentences saying what you built or what the fix is.
- Then give the code in a fenced code block with the language, e.g. ```python.
  Write complete, runnable code (no "..." placeholders) with sensible names and brief comments.
- For a single file, use exactly one code block. For several files, use one block per file
  and put the file name as a comment on its first line (e.g. `# app.py` or `// index.js`).
- End with short notes: how to run it, and anything important (edge cases, complexity).
- For questions that don't need code (concepts, comparisons), answer in plain prose and
  use small inline snippets only."""


async def _code(state: AgentState) -> str:
    response = await get_model("coding").ainvoke(
        [
            SystemMessage(CODE_PROMPT),
            *chat_memory.to_langchain(state.get("history", [])),
            HumanMessage(state["prompt"]),
        ]
    )
    return response.text


# ---------------------------------------------------------------- node

async def coding_agent(state: AgentState) -> dict:
    if await _mode(state) == "website":
        answer = await _website(state)
        if answer:
            return {"ai_response": answer}
        # Structured output failed (bad/cut-off JSON): still give the user code.
        logger.warning("falling back to code mode for a website request")
    return {"ai_response": await _code(state)}
