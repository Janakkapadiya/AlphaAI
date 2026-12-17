import { TooltipProvider } from '@/components/ui/tooltip'
import { AuthProvider } from './auth/AuthProvider'
import { useAuth } from './auth/AuthContext'
import { missingFirebaseEnv } from './lib/firebase'
import { ChatPage } from './pages/ChatPage'
import { LoginPage } from './pages/LoginPage'

function Screens() {
  const { user, loading } = useAuth()

  if (loading) {
    return (
      <div className="grid min-h-svh place-items-center">
        <div
          className="size-8 animate-spin rounded-full border-3 border-muted border-t-primary"
          role="status"
          aria-label="Loading"
        />
      </div>
    )
  }
  return user ? <ChatPage /> : <LoginPage />
}

function SetupNotice() {
  return (
    <main className="grid min-h-svh place-items-center p-6">
      <div className="w-full max-w-md rounded-xl border bg-card p-7 shadow-sm">
        <h1 className="text-xl font-semibold">AlphaAI</h1>
        <p className="mt-1 text-sm text-muted-foreground">Firebase isn't configured yet.</p>
        <p className="mt-4 text-sm">
          Copy <code className="rounded bg-muted px-1.5 py-0.5">frontend/.env.example</code> to{' '}
          <code className="rounded bg-muted px-1.5 py-0.5">frontend/.env.local</code> and fill in:
        </p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
          {missingFirebaseEnv.map((name) => (
            <li key={name}>
              <code className="rounded bg-muted px-1.5 py-0.5">{name}</code>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-muted-foreground">
          Then restart <code>npm run dev</code>. Vite only reads env files at startup.
        </p>
      </div>
    </main>
  )
}

function App() {
  if (missingFirebaseEnv.length > 0) {
    return <SetupNotice />
  }
  return (
    <TooltipProvider delayDuration={300}>
      <AuthProvider>
        <Screens />
      </AuthProvider>
    </TooltipProvider>
  )
}

export default App
