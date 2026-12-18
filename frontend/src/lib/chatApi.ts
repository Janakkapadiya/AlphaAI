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

/** A file uploaded to S3 (POST /agent/upload). PDFs are also indexed for questions (RAG). */
export interface UploadedFile {
  key: string
  name: string
  content_type: string
  size: number
  url: string
  pages?: number | null
  chunks?: number | null
  note?: string | null // why a PDF can't be searched (scanned, protected, ...)
}

/** What a message sends about each attached file. */
export type Attachment = Pick<UploadedFile, 'key' | 'name' | 'content_type'>

export const ACCEPTED_FILES = 'application/pdf,image/png,image/jpeg,image/gif,image/webp'
export const MAX_FILE_BYTES = 10 * 1024 * 1024
export const MAX_ATTACHMENTS = 5

export function uploadFile(file: File) {
  const body = new FormData()
  body.append('file', file)
  return apiFetch<UploadedFile>('/agent/upload', { method: 'POST', body })
}

const mdText = (text: string) => text.replace(/\[/g, '(').replace(/\]/g, ')').replace(/"/g, "'").replace(/\n/g, ' ').trim()

/** The user's message as saved by the backend (agent_controller.message_content):
 *  the text, then one line per attachment. Built the same way here so the
 *  message shown right away matches the one loaded after a refresh. */
export function messageContent(prompt: string, attachments: Attachment[]) {
  const lines = attachments.map((a) =>
    a.content_type.startsWith('image/')
      ? `![${mdText(a.name)}](/api/agent/media/${a.key})`
      : `[${mdText(a.name)}](/api/agent/media/${a.key} "PDF")`,
  )
  return [prompt.trim(), ...lines].filter(Boolean).join('\n\n')
}

const UPLOADED_IMAGE = /^!\[([^\]]*)\]\(\/api\/agent\/media\/(uploads\/[^)\s]+)\)$/
const UPLOADED_PDF = /^\[([^\]]*)\]\(\/api\/agent\/media\/(uploads\/[^)\s]+) "PDF"\)$/
const IMAGE_TYPES: Record<string, string> = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp' }

/** The reverse of messageContent: a saved user message -> its text and attachments
 *  (used to show them, and to retry a question after a page refresh). */
export function parseUserContent(content: string): { text: string; attachments: Attachment[] } {
  const blocks = content.split('\n\n')
  const attachments: Attachment[] = []
  while (blocks.length) {
    const last = blocks[blocks.length - 1].trim()
    const image = UPLOADED_IMAGE.exec(last)
    const pdf = image ? null : UPLOADED_PDF.exec(last)
    if (!image && !pdf) break
    const [, name, key] = (image ?? pdf)!
    const ext = key.split('.').pop()?.toLowerCase() ?? ''
    attachments.unshift({ key, name, content_type: image ? (IMAGE_TYPES[ext] ?? 'image/png') : 'application/pdf' })
    blocks.pop()
  }
  return { text: blocks.join('\n\n').trim(), attachments }
}

/** Saves the prompt, runs the LangGraph agents, saves and returns the AI's answer.
 *  `retry`: the same question again after a failed answer (it isn't saved twice). */
export function askAgent(
  conversationId: string,
  prompt: string,
  agent: AgentChoice = 'auto',
  attachments: Attachment[] = [],
  retry = false,
) {
  return apiFetch<string>('/agent/chat', {
    method: 'POST',
    body: JSON.stringify({ conversation_id: conversationId, prompt, agent, attachments, retry }),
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
