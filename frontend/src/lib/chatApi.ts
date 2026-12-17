import { ApiError, apiFetch } from './api'

/** Mirrors backend services/chat model/conversation.py (Mongo `_id` by alias). */
export interface Conversation {
  _id: string
  title: string
  user_id: string
  created_at: string
  updated_at: string
}

export type Role = 'user' | 'assistant'

/** Mirrors backend services/chat model/message.py. */
export interface Message {
  _id: string
  conversation_id: string
  role: Role
  content: string
  created_at: string
  updated_at: string
}

export const DEFAULT_TITLE = 'New Chat'

// ---- chat service (through the gateway: /api/chat/...) ----

export function createConversation() {
  return apiFetch<Conversation>('/chat/create-conversation', { method: 'POST' })
}

/** Newest-updated first. */
export function getConversations() {
  return apiFetch<Conversation[]>('/chat/get-conversations')
}

/** The backend returns newest first; this returns them oldest first, ready to display. */
export async function getMessages(conversationId: string) {
  const messages = await apiFetch<Message[]>(`/chat/get-messages/${encodeURIComponent(conversationId)}`)
  return messages.reverse()
}

export function updateConversation(id: string, title: string) {
  return apiFetch<Conversation>('/chat/update-conversation', {
    method: 'POST',
    body: JSON.stringify({ id, title }),
  })
}

// ---- agent service (/api/agent/chat) ----

/** The agent chips: "auto" lets the backend router decide; the rest match the
 *  agent names in the LangGraph graph (backend graph/state.py AgentChoice). */
export type AgentChoice = 'auto' | 'chat' | 'coding' | 'pdf' | 'ppt' | 'vision' | 'search'

/** Saves the prompt, runs the LangGraph agents, saves and returns the AI's answer. */
export function askAgent(conversationId: string, prompt: string, agent: AgentChoice = 'auto') {
  return apiFetch<string>('/agent/chat', {
    method: 'POST',
    body: JSON.stringify({ conversation_id: conversationId, prompt, agent }),
  })
}

/** A short title from the first prompt, e.g. "How do I reverse a linked list in…". */
export function titleFromPrompt(prompt: string, max = 40) {
  const oneLine = prompt.replace(/\s+/g, ' ').trim()
  return oneLine.length > max ? `${oneLine.slice(0, max).trimEnd()}…` : oneLine
}

/** Turns a chat/agent failure into a sentence for the UI. */
export function describeChatError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 401) return 'Your session expired. Refresh the page to sign in again.'
    if (err.status === 404) return 'This conversation no longer exists.'
    // FastAPI errors look like {"detail": "..."}
    try {
      const body = JSON.parse(err.message) as { detail?: unknown }
      if (typeof body.detail === 'string') return body.detail
    } catch {
      // not JSON: fall through
    }
    if (err.status >= 500) {
      return `Server error (${err.status}). Are the gateway, chat (8002) and agent (8003) services running?`
    }
    return `The server returned ${err.status}.`
  }
  if (err instanceof TypeError) return 'Could not reach the gateway. Is it running on port 8000?'
  return err instanceof Error ? err.message : String(err)
}
