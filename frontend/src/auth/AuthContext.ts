import { createContext, useContext } from 'react'
import type { User } from 'firebase/auth'
/**
 * Progress of getting the backend user (the user itself is in Redux: userData).
 * `source` says where it came from:
 *  - 'login':   POST /auth/login (new session, full MongoDB user)
 *  - 'session': GET /me (existing Redis session, reused on page load)
 */
export type SyncStatus =
  | { state: 'idle' }
  | { state: 'syncing' }
  | { state: 'synced'; source: 'login' | 'session' }
  | { state: 'error'; message: string }

export interface AuthState {
  /** The Firebase user, or null when signed out. */
  user: User | null
  /** True until Firebase reports the initial sign-in state. */
  loading: boolean
  sync: SyncStatus
  /** Sends the user to the backend again (e.g. after a profile change). */
  resync: () => void
  /**
   * Pause automatic syncing on sign-in. Used during sign-up: the backend only
   * saves profile fields when it first creates the user, so we wait until the
   * name is set, then call resync().
   */
  holdSync: (hold: boolean) => void
  signOut: () => Promise<void>
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside <AuthProvider>')
  }
  return ctx
}
