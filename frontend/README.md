# AlphaAI frontend

React 19 + TypeScript + Vite, styled with Tailwind CSS v4 and shadcn/ui.

## Run

```bash
npm install
npm run dev      # http://localhost:5173
```

Needs `frontend/.env.local` with the `VITE_FIREBASE_*` keys (see `.env.example`)
and the backend running. In dev, Vite proxies `/api/*` to the gateway on
`http://127.0.0.1:8000` (with `/api` stripped), so there's no CORS setup.

```bash
npm run build    # type-check + production build
npm run lint
```

## Layout

| Path | What |
| --- | --- |
| `src/pages/` | `LoginPage`, `ChatPage` (chat state lives here) |
| `src/components/chat/` | `ChatSidebar`, `MessageList` (markdown, code blocks, image gallery), `Composer` (agent chips) |
| `src/components/ui/` | shadcn/ui components (add more with `npx shadcn@latest add <name>`) |
| `src/auth/` | Firebase sign-in + backend session (`AuthProvider`) |
| `src/lib/` | `api.ts` (fetch helper), `chatApi.ts` (chat/agent calls), `firebase.ts`, `utils.ts` |
| `src/redux/` | Redux Toolkit store with the logged-in user |
| `src/index.css` | Tailwind + shadcn theme (violet brand), syntax colours, scrollbars |
