# AlphaAI Backend: Progress Notes

Last updated: 2026-12-14

## Stack

- **Python 3.13** with **FastAPI** and **uvicorn**
- **uv workspace**: root `backend/pyproject.toml` has `members = ["shared", "gateway", "services/*"]`, and all members share one virtual environment
- **MongoDB** through **pymongo**'s `AsyncMongoClient` (no ODM; plain dicts plus Pydantic models)
- **Firebase** handles login. The backend never stores passwords; it stores users by `firebase_uid`
- The team's reference code is Node/Express/Mongoose. We translate it to Python rather than copying it

## Structure

```
backend/
├── pyproject.toml            # uv workspace root
├── gateway/                  # port 8000, the public entry point; proxies to services
│   ├── .env                  # PORT, AUTH_SERVICE_URL
│   └── src/gateway/
│       ├── config.py         # Settings: port, auth_service_url, mongo_uri
│       ├── proxy.py          # forward(): httpx-based reverse proxy
│       └── main.py           # "/" and "/auth/{path:path}" → auth service
├── services/
│   ├── auth/                 # port 8001
│   │   ├── .env              # PORT, MONGO_URI, (optional) MONGO_DB_NAME
│   │   └── src/auth/
│   │       ├── config/
│   │       │   ├── settings.py   # Settings; .env loaded by absolute path
│   │       │   ├── database.py   # connect_db / close_db / get_db
│   │       │   └── __init__.py   # re-exports settings, connect_db, close_db, get_db
│   │       ├── model/
│   │       │   ├── user.py       # User model (IN PROGRESS)
│   │       │   └── __init__.py   # empty, needs exports
│   │       └── main.py           # lifespan connects DB; route "/"
│   (agent_runtime/ removed 2026-12-15: it was an empty template. To re-create it:
│    `uv init --package services/agent_runtime` from backend/)
└── shared/                   # shared workspace package (empty so far)
```

**Why `src/auth/` inside `services/auth/`:** `services/auth` is the project folder (pyproject, .env). `src/auth` is the importable package, which is why imports read `from auth.config import ...`. The package folder keeps `auth.config` and `gateway.config` from colliding in the shared venv, and `uv_build` expects `src/<name>/` by default.

## How to run

```
# terminal 1
cd backend/services/auth
uv run auth          # http://127.0.0.1:8001

# terminal 2
cd backend/gateway
uv run gateway       # http://127.0.0.1:8000
```

Test: `http://127.0.0.1:8000/auth/` should return `{"message": "hello from auth service"}`.

## Decisions made

1. **Gateway proxy:** `express-http-proxy` is Node-only and can't be used here. We use **httpx** (`gateway/src/gateway/proxy.py`) instead.
   - The gateway **strips the `/auth` prefix**, so auth routes are defined without it: `@app.get("/")` in auth is `/auth/` through the gateway, and `@app.post("/login")` will be `/auth/login`.
   - A shorter non-streaming proxy is possible. If you switch to it, drop the `content-length` and `content-encoding` response headers. Also note that copying headers into a dict merges multiple `Set-Cookie` headers, which matters only if auth starts setting cookies.
2. **DB connection:** opened in a FastAPI `lifespan` in auth `main.py`, with a ping at startup so a bad `MONGO_URI` fails immediately.
3. **User model** mirrors the team's Mongoose schema (`firebaseUid` unique, `name`, `email`, `avatar`, `timestamps: true`). We use one model for now, with no `UserPublic` and no `EmailStr`, to match the Node version.

## Bugs already fixed (don't reintroduce)

- Auth `main.py` used to create `app = FastAPI(...)` **twice**. The second one replaced the first and dropped every route, so everything returned 404. Create `app` once, after defining `lifespan`.
- Auth's route was `/auth`, but the gateway strips that prefix. Use `/`.
- `env_file=".env"` is relative to the folder you run from. Auth now uses an absolute path. The **gateway's `config.py` still uses the relative path**, so run it from `backend/gateway`.

## Current state / next steps

- [ ] **Finish `model/user.py`.** It's half-written (`class User` has no body yet). Target:

  ```python
  from datetime import datetime, timezone
  from typing import Annotated

  from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

  from auth.config import get_db

  PyObjectId = Annotated[str, BeforeValidator(str)]


  def utc_now() -> datetime:
      return datetime.now(timezone.utc)


  class User(BaseModel):
      model_config = ConfigDict(populate_by_name=True)

      id: PyObjectId | None = Field(default=None, alias="_id")
      firebase_uid: str
      name: str | None = None
      email: str | None = None
      avatar: str | None = None
      created_at: datetime = Field(default_factory=utc_now)
      updated_at: datetime = Field(default_factory=utc_now)


  def users_collection():
      return get_db()["users"]
  ```

  The file currently names it `pyObjectId` (lowercase `p`). Either name works if it's used consistently.

- [ ] **`model/__init__.py`:** `from auth.model.user import User, users_collection`
- [ ] **Unique index** (Mongoose `unique: true`): add to `connect_db()` after the ping:
  `await db["users"].create_index("firebase_uid", unique=True)`
- [ ] **Tidy-up:** in gateway `main.py`, move the `auth_proxy` route above `start()`
- [ ] **Next feature: Firebase token verification.** Install `firebase-admin` and get a service-account key from the Firebase console (keep it out of git). The frontend sends the Firebase ID token, and the backend verifies it and upserts the user:

  ```python
  await users_collection().update_one(
      {"firebase_uid": uid},
      {
          "$set": {"name": name, "email": email, "avatar": avatar, "updated_at": utc_now()},
          "$setOnInsert": {"created_at": utc_now()},
      },
      upsert=True,
  )
  ```

## Mongoose → Python cheat sheet

| Mongoose | Python |
|---|---|
| `new mongoose.Schema({...})` | `class X(BaseModel)` |
| `unique: true` | `create_index(field, unique=True)` in `connect_db()` |
| field without `required` | `str \| None = None` |
| `timestamps: true` | `created_at` / `updated_at`; set `updated_at` yourself on each update |
| automatic `_id` | `id: PyObjectId \| None = Field(default=None, alias="_id")` |
| `mongoose.model("User", schema)` | `get_db()["users"]` |
| `.select("-field")` | a separate response model, e.g. `UserPublic`, used as `response_model` |
| `findOneAndUpdate(..., {upsert: true})` | `update_one(filter, update, upsert=True)` |

## Working preference

Claude should **explain and guide**, not edit project files, unless explicitly asked.
