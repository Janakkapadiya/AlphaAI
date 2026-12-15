import { useState } from 'react'
import type { User } from 'firebase/auth'
import { useAuth, type SyncStatus } from '../auth/AuthContext'
import { useAppSelector } from '../redux/store'

export function HomePage() {
  const { user, sync, resync, signOut } = useAuth()
  // const { userData } = useSelector((state) => state.user)
  const userData = useAppSelector((state) => state.user.userData)
  const [signingOut, setSigningOut] = useState(false)

  if (!user) return null

  async function handleSignOut() {
    setSigningOut(true)
    await signOut()
  }

  const displayName = user.displayName || user.email || 'Signed in'

  return (
    <main className="card">
      <div className="profile">
        <Avatar user={user} />
        <div>
          <h1 className="profile-name">{displayName}</h1>
          {user.displayName && user.email && <p className="muted">{user.email}</p>}
        </div>
      </div>

      <SyncBanner sync={sync} onRetry={resync} />

      <dl className="details">
        <dt>Firebase UID</dt>
        <dd>
          <code>{user.uid}</code>
        </dd>
        <dt>Provider</dt>
        <dd>{user.providerData[0]?.providerId ?? 'unknown'}</dd>
        {/* Only the full MongoDB user (from /login) has created_at; the session doesn't. */}
        {userData && 'created_at' in userData && (
          <>
            <dt>Member since</dt>
            <dd>{new Date(userData.created_at).toLocaleString()}</dd>
          </>
        )}
      </dl>

      <button type="button" className="btn" onClick={handleSignOut} disabled={signingOut}>
        {signingOut ? 'Signing out…' : 'Sign out'}
      </button>
    </main>
  )
}

function Avatar({ user }: { user: User }) {
  const [broken, setBroken] = useState(false)
  const initial = (user.displayName || user.email || '?').charAt(0).toUpperCase()

  if (user.photoURL && !broken) {
    return (
      <img
        className="avatar"
        src={user.photoURL}
        alt=""
        referrerPolicy="no-referrer"
        onError={() => setBroken(true)}
      />
    )
  }
  return (
    <div className="avatar" aria-hidden="true">
      {initial}
    </div>
  )
}

function SyncBanner({ sync, onRetry }: { sync: SyncStatus; onRetry: () => void }) {
  switch (sync.state) {
    case 'idle':
      return null
    case 'syncing':
      return <div className="alert alert-info">Saving your account to AlphaAI…</div>
    case 'synced':
      return sync.source === 'session' ? (
        <div className="alert alert-ok">Signed in. Session restored from the AlphaAI backend.</div>
      ) : (
        <div className="alert alert-ok">Signed in and saved to the AlphaAI backend.</div>
      )
    case 'error':
      return (
        <div className="alert alert-warn" role="alert">
          <strong>Signed in with Firebase, but the backend sync failed.</strong>
          <span>{sync.message}</span>
          <button type="button" className="link" onClick={onRetry}>
            Try again
          </button>
        </div>
      )
  }
}
