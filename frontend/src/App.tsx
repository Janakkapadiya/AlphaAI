import { AuthProvider } from './auth/AuthProvider'
import { useAuth } from './auth/AuthContext'
import { missingFirebaseEnv } from './lib/firebase'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'

function Screens() {
  const { user, loading } = useAuth()

  if (loading) {
    return <div className="spinner" role="status" aria-label="Loading" />
  }
  return user ? <HomePage /> : <LoginPage />
}

function SetupNotice() {
  return (
    <main className="card">
      <h1 className="brand">AlphaAI</h1>
      <p className="subtitle">Firebase isn't configured yet.</p>
      <p>
        Copy <code>frontend/.env.example</code> to <code>frontend/.env.local</code> and fill in:
      </p>
      <ul className="env-list">
        {missingFirebaseEnv.map((name) => (
          <li key={name}>
            <code>{name}</code>
          </li>
        ))}
      </ul>
      <p className="muted">
        Then restart <code>npm run dev</code>. Vite only reads env files at startup.
      </p>
    </main>
  )
}

function App() {
  if (missingFirebaseEnv.length > 0) {
    return <SetupNotice />
  }
  return (
    <AuthProvider>
      <Screens />
    </AuthProvider>
  )
}

export default App
