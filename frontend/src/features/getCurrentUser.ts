import { ApiError, apiFetch, type SessionUser } from '../lib/api'

/**
 * GET /me on the gateway: the user from the Redis session, using the
 * `session` cookie the browser sends automatically.
 * Returns null when there's no valid session (401), so the caller can log in.
 */
export async function getCurrentUser(): Promise<SessionUser | null> {
  try {
    // const { data } = await api.get("/api/me")
    return await apiFetch<SessionUser>('/me')
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return null
    throw err
  }
}
