from fastapi import Request
from starlette.responses import StreamingResponse

from gateway.proxy import forward


# export const proxyWithHeader = (serviceUrl) => proxy(serviceUrl, {
#     proxyReqOptDecorator: (proxyReqOpts, srcReq) => {
#         proxyReqOpts.headers["x-user-id"] = srcReq.user.userId
#     }
# })
async def proxy_with_header(request: Request, service_url: str, path: str) -> StreamingResponse:
    """Forward to a service, telling it who's calling via `x-user-id`.

    Use only on routes behind `protect`: it put the Redis session on
    request.state.user. The service trusts this header instead of checking
    the session itself.
    """
    user_id = request.state.user["user_id"]
    return await forward(request, service_url, path, extra_headers={"x-user-id": user_id})
