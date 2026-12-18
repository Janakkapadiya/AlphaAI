/** The user document the auth service returns (mirrors backend model/user.py). */
export interface BackendUser {
  firebase_uid: string
  name: string | null
  email: string | null
  avatar: string | null
  created_at: string
  updated_at: string
}

/** The session the gateway returns from GET /me (mirrors backend shared/session.py). */
export interface SessionUser {
  user_id: string
  name: string | null
  email: string | null
  avatar: string | null
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/**
 * fetch() against the gateway (via the Vite /api proxy). Same-origin, so the
 * browser sends and stores cookies (e.g. the `session` cookie from /login)
 * automatically.
 */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  // JSON by default; FormData (file uploads) sets its own multipart Content-Type.
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(`/api${path}`, { ...init, headers })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new ApiError(res.status, text || res.statusText)
  }
  return (await res.json()) as T
}

/** Turns an apiFetch failure into a sentence for the UI. */
export function describeApiError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 404) {
      return 'The backend route was not found (404). Is the gateway up to date?'
    }
    if (err.status === 401 || err.status === 403) {
      return 'The backend rejected the Firebase token.'
    }
    if (err.status === 422) {
      return `The backend didn't accept the request body: ${err.message}`
    }
    if (err.status >= 500) {
      return `The gateway or auth service returned ${err.status}. Are both running (ports 8000 and 8001)?`
    }
    return `The backend returned ${err.status}: ${err.message}`
  }
  if (err instanceof TypeError) {
    return 'Could not reach the gateway. Is it running on port 8000?'
  }
  return err instanceof Error ? err.message : String(err)
}
