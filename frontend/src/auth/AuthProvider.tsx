import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { onAuthStateChanged, signOut as firebaseSignOut, type User } from 'firebase/auth'
import { getFirebaseAuth } from '../lib/firebase'
import { apiFetch, describeApiError, type BackendUser } from '../lib/api'
import { getCurrentUser } from '../features/getCurrentUser'
import { useAppDispatch } from '../redux/store'
import { setUserdata } from '../redux/userSlice'
import { AuthContext, type AuthState, type SyncStatus } from './AuthContext'

/** True if `u` is still the signed-in Firebase user (not signed out or switched). */
function stillCurrent(u: User): boolean {
  return getFirebaseAuth().currentUser?.uid === u.uid
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [sync, setSync] = useState<SyncStatus>({ state: 'idle' })
  const dispatch = useAppDispatch()
  // While true, sign-ins don't sync automatically (see holdSync in AuthContext).
  const holdSyncRef = useRef(false)
  // The first onAuthStateChanged call is the page load (Firebase restoring
  // the login); later calls are real sign-ins from the login page.
  const pageLoadRef = useRef(true)

  // POST /auth/login with { token } in the body: the backend verifies it,
  // finds or creates the user in MongoDB and sets the `session` cookie.
  const syncUser = useCallback(async (u: User) => {
    setSync({ state: 'syncing' })
    try {
      const token = await u.getIdToken()
      const backendUser = await apiFetch<BackendUser>('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ token }),
      })
      if (stillCurrent(u)) {
        dispatch(setUserdata(backendUser))
        setSync({ state: 'synced', source: 'login' })
      }
    } catch (err) {
      if (stillCurrent(u)) setSync({ state: 'error', message: describeApiError(err) })
    }
  }, [dispatch])

  // POST /auth/logout deletes the Redis session and clears the cookie,
  // then Firebase signs out. A failed logout call still signs out locally.
  const signOutEverywhere = useCallback(async () => {
    try {
      await apiFetch('/auth/logout', { method: 'POST' })
    } catch (err) {
      console.warn('Backend logout failed:', describeApiError(err))
    }
    await firebaseSignOut(getFirebaseAuth())
  }, [])

  // Page load: the session cookie decides whether you're logged in (like the
  // team's App useEffect -> getCurrentUser). Firebase remembering you is not
  // enough: no valid session (deleted cookie, expired, logged out) -> sign out
  // completely and show the login page. The spinner stays up meanwhile.
  const restoreSession = useCallback(
    async (u: User) => {
      try {
        const me = await getCurrentUser()
        if (!stillCurrent(u)) return
        if (me && me.email === u.email) {
          dispatch(setUserdata(me))
          setSync({ state: 'synced', source: 'session' })
          setUser(u)
          setLoading(false)
        } else {
          // No session, or it belongs to a different account.
          // Firebase's sign-out fires onAuthStateChanged(null) -> login page.
          await signOutEverywhere()
        }
      } catch (err) {
        // Gateway unreachable etc.: we can't tell, so show the error and a retry.
        if (!stillCurrent(u)) return
        setSync({ state: 'error', message: describeApiError(err) })
        setUser(u)
        setLoading(false)
      }
    },
    [dispatch, signOutEverywhere],
  )

  useEffect(() => {
    // Fires once on load (restored Firebase login or null), then on every sign-in/out.
    return onAuthStateChanged(getFirebaseAuth(), (u) => {
      const isPageLoad = pageLoadRef.current
      pageLoadRef.current = false
      if (u && isPageLoad) {
        void restoreSession(u) // decides user/loading once /me answers
        return
      }
      setUser(u)
      setLoading(false)
      if (u) {
        if (!holdSyncRef.current) void syncUser(u)
      } else {
        dispatch(setUserdata(null))
        setSync({ state: 'idle' })
      }
    })
  }, [syncUser, restoreSession, dispatch])

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      sync,
      resync: () => {
        const current = getFirebaseAuth().currentUser
        if (current) void syncUser(current)
      },
      holdSync: (hold: boolean) => {
        holdSyncRef.current = hold
      },
      signOut: signOutEverywhere,
    }),
    [user, loading, sync, syncUser, signOutEverywhere],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
