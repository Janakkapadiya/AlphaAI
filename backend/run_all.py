"""Run all four services in ONE process (used by the combined Dockerfile for Render).

One process shares Python and the common libraries, so the whole backend fits in
Render's free 512 MB. Only the gateway is public (0.0.0.0:$PORT); auth, chat and
agent listen on 127.0.0.1, so they can only be reached through the gateway.

Each service still reads its own settings file: set GATEWAY_ENV_FILE, AUTH_ENV_FILE,
CHAT_ENV_FILE and AGENT_ENV_FILE (on Render: /etc/secrets/<name>.env).
"""

import asyncio
import contextlib
import os
import signal
import sys

import uvicorn

SERVICES = [
    ("auth.main:app", "127.0.0.1", 8001),
    ("chat.main:app", "127.0.0.1", 8002),
    ("agent.main:app", "127.0.0.1", 8003),
    ("gateway.main:app", "0.0.0.0", int(os.getenv("PORT", "8000"))),
]


class Server(uvicorn.Server):
    # uvicorn swaps the process signal handlers per server; with four servers in one
    # process only one would hear Ctrl+C / SIGTERM, so main() handles signals instead
    @contextlib.contextmanager
    def capture_signals(self):
        yield


async def main() -> None:
    servers = [Server(uvicorn.Config(app, host=host, port=port)) for app, host, port in SERVICES]

    def stop_all(*_):
        for server in servers:
            server.should_exit = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop_all)

    async def run(server: Server) -> None:
        await server.serve()
        if not server.started:  # startup failed: stop the rest so the container restarts
            stop_all()

    await asyncio.gather(*(run(server) for server in servers))

    if not all(server.started for server in servers):
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
