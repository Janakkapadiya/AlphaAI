import { useState, type FormEvent } from 'react'
import { FirebaseError } from 'firebase/app'
import {
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
  updateProfile,
} from 'firebase/auth'
import { getFirebaseAuth, googleProvider } from '../lib/firebase'
import { useAuth } from '../auth/AuthContext'

type Mode = 'signin' | 'signup'

/** Maps Firebase error codes to messages; null means "say nothing". */
function describeAuthError(err: unknown): string | null {
  if (!(err instanceof FirebaseError)) {
    return err instanceof Error ? err.message : 'Something went wrong.'
  }
  switch (err.code) {
    case 'auth/popup-closed-by-user':
    case 'auth/cancelled-popup-request':
      return null
    case 'auth/invalid-credential':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
      return 'Email or password is incorrect.'
    case 'auth/email-already-in-use':
      return 'An account with this email already exists. Sign in instead.'
    case 'auth/weak-password':
      return 'Password must be at least 6 characters.'
    case 'auth/invalid-email':
      return "That email address isn't valid."
    case 'auth/too-many-requests':
      return 'Too many attempts. Wait a moment and try again.'
    case 'auth/operation-not-allowed':
      return 'This sign-in method is not enabled in the Firebase console (Authentication → Sign-in method).'
    case 'auth/popup-blocked':
      return 'The browser blocked the Google popup. Allow popups for this site and try again.'
    case 'auth/network-request-failed':
      return 'Network error. Check your connection.'
    default:
      return err.message
  }
}

export function LoginPage() {
  const { resync, holdSync } = useAuth()
  const [mode, setMode] = useState<Mode>('signin')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      // On success AuthProvider sees the new user and this page unmounts.
    } catch (err) {
      setError(describeAuthError(err))
      setBusy(false)
    }
  }

  function handleGoogle() {
    void run(async () => {
      await signInWithPopup(getFirebaseAuth(), googleProvider)
    })
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    void run(async () => {
      const auth = getFirebaseAuth()
      if (mode === 'signin') {
        await signInWithEmailAndPassword(auth, email, password)
        return
      }
      // The backend saves name/email/avatar only when it creates the user, so
      // hold the automatic sync until the name is on the account.
      holdSync(true)
      try {
        const cred = await createUserWithEmailAndPassword(auth, email, password)
        const displayName = name.trim()
        if (displayName) {
          await updateProfile(cred.user, { displayName })
          // New token, so its `name` claim includes the display name.
          await cred.user.getIdToken(true)
        }
      } finally {
        holdSync(false)
        resync() // does nothing if sign-up failed and nobody is signed in
      }
    })
  }

  function switchMode() {
    setMode(mode === 'signin' ? 'signup' : 'signin')
    setError(null)
  }

  const isSignup = mode === 'signup'

  return (
    <main className="card">
      <h1 className="brand">AlphaAI</h1>
      <p className="subtitle">{isSignup ? 'Create your account' : 'Sign in to continue'}</p>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <button type="button" className="btn" onClick={handleGoogle} disabled={busy}>
        <GoogleIcon />
        Continue with Google
      </button>

      <div className="divider">or</div>

      <form className="form" onSubmit={handleSubmit}>
        {isSignup && (
          <label className="field">
            Name
            <input
              type="text"
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        )}
        <label className="field">
          Email
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="field">
          Password
          <input
            type="password"
            autoComplete={isSignup ? 'new-password' : 'current-password'}
            required
            minLength={6}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Please wait…' : isSignup ? 'Create account' : 'Sign in'}
        </button>
      </form>

      <p className="switch">
        {isSignup ? 'Already have an account?' : "Don't have an account?"}{' '}
        <button type="button" className="link" onClick={switchMode} disabled={busy}>
          {isSignup ? 'Sign in' : 'Create one'}
        </button>
      </p>
    </main>
  )
}

function GoogleIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
      <path
        fill="#FFC107"
        d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"
      />
      <path
        fill="#FF3D00"
        d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"
      />
      <path
        fill="#4CAF50"
        d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z"
      />
      <path
        fill="#1976D2"
        d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"
      />
    </svg>
  )
}
