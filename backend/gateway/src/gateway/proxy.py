import httpx
from fastapi import Request
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

# Headers that must not be forwarded between hops
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length",
}

# Headers only the gateway may set. Dropped from what the browser sends, so
# nobody can pretend to be another user by sending their own x-user-id.
TRUSTED = {"x-user-id"}

# Long read timeout: the agent can take a minute or more to generate a whole
# website. Connecting stays quick to fail if a service is down.
client = httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=5.0))


async def forward(
    request: Request,
    target_base: str,
    path: str,
    extra_headers: dict[str, str] | None = None,
) -> StreamingResponse:
    url = f"{target_base.rstrip('/')}/{path}"
    headers = {
        k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP | TRUSTED
    }
    if extra_headers:
        headers.update(extra_headers)

    upstream_req = client.build_request(
        request.method,
        url,
        params=request.query_params,
        headers=headers,
        content=await request.body(),
    )
    upstream = await client.send(upstream_req, stream=True)

    response_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP}
    return StreamingResponse(
        upstream.aiter_raw(),
        status_code=upstream.status_code,
        headers=response_headers,
        background=BackgroundTask(upstream.aclose),  # closes the upstream connection
    )
