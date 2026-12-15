from fastapi import Request


# export const getCurrentUser = async (req, res) => {
#     return res.status(200).json(req.user)
# }
# `protect` ran first and put the Redis session on request.state.user.
# The catch -> 500 isn't needed: FastAPI returns 500 on unexpected errors.
async def get_current_user(request: Request) -> dict:
    return request.state.user
