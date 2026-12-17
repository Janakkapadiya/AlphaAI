# AlphaAI: Progress Notes

Last updated: 2026-12-18. Part 1 of the tutorial is complete.

We're translating the team's Node/Express/Mongoose tutorial ("cortexAI") into
Python (FastAPI) plus React + TypeScript. The chat UI is our own design, not a port.

## Stack

- **Backend:** Python 3.13, FastAPI + uvicorn. A **uv workspace** in `backend/` (members `shared`, `gateway`, `services/*`) shares one venv.
- **Data:**
  - MongoDB through pymongo `AsyncMongoClient`, with plain Pydantic models and no ODM.
  - Redis (Docker, `backend/docker-compose.yml`) for sessions and conversation memory.
- **Auth:** Firebase. The frontend signs in, and the backend verifies the ID token with firebase-admin.
- **AI:**
  - LangGraph 1.x with Groq (`langchain-groq`, model `openai/gpt-oss-120b`).
  - Tavily for web search with images.
- **Frontend:** React 19, TypeScript, Vite 8, Tailwind CSS v4, shadcn/ui (radix-nova), Redux Toolkit, react-markdown.

## Services

| Service | Port | What it does |
| --- | --- | --- |
| gateway | 8000 | Public entry point. `/auth/*` is open; `/chat/*` and `/agent/*` go through `protect` (session cookie → Redis) and get a trusted `x-user-id` header. `GET /me` |
| auth | 8001 | `POST /login`: verifies the Firebase token, finds or creates the user (`alphaai_auth`), creates a Redis session and sets the httpOnly `session` cookie. `POST /logout` |
| chat | 8002 | Conversations and messages in `alphaai_chat`, with ownership checks: `/create-conversation`, `/get-conversations`, `/update-conversation`, `/save-message`, `/get-messages/{id}` |
| agent | 8003 | `POST /chat {prompt, conversation_id, agent}`. Runs the LangGraph graph, saves both messages to chat and updates Redis memory |
| frontend | 5173 | Vite dev server. Proxies `/api/*` to the gateway (strips `/api`), so there's no CORS |

`shared/` holds the Redis client and session helpers (`session-<uuid>` → `{user_id, name, email, avatar}`, 7 days).

## Agent graph

```
START → router ─┬─ chat ─────────→ END
                ├─ search → chat → END   (Tavily results + images → chat answers with sources)
                └─ coding | pdf | ppt | vision → END   (placeholders for now)
```

- **Router:**
  - With the **Auto** chip, Groq picks the agent using structured output and a short recap of recent messages.
  - With any other chip, it uses that agent directly, with no LLM call.
- **Memory:** Redis key `memory-<conversation_id>` holds the last 20 messages and expires after 7 days. It's rebuilt from MongoDB if missing.
- **Search:** Tavily, 5 results and 4 images. The answer is stored as markdown: image gallery, cited answer, then the **Sources** list.

## How to run

```bash
cd backend
docker compose up -d       # Redis
uv run gateway             # each in its own terminal
uv run auth
uv run chat
uv run agent

cd frontend
npm run dev                # http://localhost:5173
```

Run `uv` commands from `backend/`: the root `pyproject.toml` lists every service, or `uv run` would uninstall them.
While a service is running, Windows locks its `.exe`, so add packages with `uv add X --no-sync`, then `uv sync --no-install-workspace --inexact`.

## Configuration (`.env` files are git-ignored)

| File | Keys |
| --- | --- |
| `backend/gateway/.env` | PORT, AUTH/CHAT/AGENT_SERVICE_URL, REDIS_URL |
| `backend/services/auth/.env` | PORT, MONGO_URI, MONGO_DB_NAME, FIREBASE_CREDENTIALS, REDIS_URL |
| `backend/services/chat/.env` | PORT, MONGO_URI, MONGO_DB_NAME |
| `backend/services/agent/.env` | PORT, MONGO_URI, MONGO_DB_NAME, GROQ_API_KEY, CHAT_SERVICE_URL, REDIS_URL, **TAVILY_API_KEY** (needed for search) |
| `frontend/.env.local` | VITE_FIREBASE_* (see `.env.example`) |

## Next (part 2)

- [ ] Coding, PDF, PPT and vision agents (placeholders now). The team uses Gemini for coding; `config/llm_models.py` `get_model()` is ready for it.
- [ ] Delete conversation (backend route + sidebar action).
- [ ] The agent service connects to MongoDB (`alphaai_agent`) but doesn't use it yet.
