import { useEffect, useMemo, useRef, useState } from 'react'
import { useAuth } from '@/auth/AuthContext'
import { Composer } from '@/components/chat/Composer'
import { MessageList, type ChatMessage } from '@/components/chat/MessageList'
import { ChatSidebar } from '@/components/chat/ChatSidebar'
import { ArtifactPanel } from '@/components/chat/ArtifactPanel'
import { ArtifactContext } from '@/components/chat/artifact-context'
import { AlertCircle, TriangleAlert } from 'lucide-react'
import { Alert, AlertAction, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { SidebarInset, SidebarProvider, SidebarTrigger } from '@/components/ui/sidebar'
import {
  DEFAULT_TITLE,
  askAgent,
  createConversation,
  describeChatError,
  getConversations,
  getMessages,
  messageContent,
  parseUserContent,
  titleFromPrompt,
  updateConversation,
  type AgentChoice,
  type Attachment,
  type Conversation,
} from '@/lib/chatApi'
import { extractArtifacts, type Artifact } from '@/lib/artifacts'

const localId = () => `local-${crypto.randomUUID()}`

function moveToTop(list: Conversation[], id: string, patch: Partial<Conversation> = {}) {
  const found = list.find((c) => c._id === id)
  return found ? [{ ...found, ...patch }, ...list.filter((c) => c._id !== id)] : list
}

export function ChatPage() {
  const { user, sync, resync, signOut } = useAuth()

  const [conversations, setConversations] = useState<Conversation[]>([])
  const [convLoaded, setConvLoaded] = useState(false)
  const [convError, setConvError] = useState<string | null>(null)

  // null = a fresh "New chat" screen; the conversation is created on the first message.
  const [activeId, setActiveId] = useState<string | null>(null)
  // Messages per conversation, loaded once and then updated locally.
  const [messagesById, setMessagesById] = useState<Record<string, ChatMessage[]>>({})
  const [loadErrors, setLoadErrors] = useState<Record<string, string>>({})
  // Conversations waiting for the agent's answer.
  const [pending, setPending] = useState<string[]>([])
  // True while the first message of a new chat is creating its conversation.
  // A ref blocks a second click in the same tick; the state updates the UI.
  const creatingRef = useRef(false)
  const [creating, setCreating] = useState(false)

  const [notice, setNotice] = useState<string | null>(null)
  // The code shown in the right-hand artifact panel (null = closed).
  const [artifact, setArtifact] = useState<Artifact | null>(null)
  const artifactContext = useMemo(
    () => ({ activeId: artifact?.id ?? null, open: setArtifact }),
    [artifact],
  )
  // Which chat is on screen, readable from async code (send) without stale closures.
  const activeIdRef = useRef(activeId)
  useEffect(() => {
    activeIdRef.current = activeId
  }, [activeId])

  // The backend `session` cookie exists only once /auth/login (fresh sign-in) or
  // /me (page load) has succeeded. Calling chat before that is a guaranteed 401,
  // so wait for it. This also reloads the list after a successful "Try again".
  const backendReady = sync.state === 'synced'

  useEffect(() => {
    if (!backendReady) return
    let cancelled = false
    getConversations()
      .then((list) => {
        if (cancelled) return
        setConversations(list)
        setConvError(null)
        setConvLoaded(true)
      })
      .catch((err) => {
        if (!cancelled) setConvError(describeChatError(err))
      })
    return () => {
      cancelled = true
    }
  }, [backendReady])

  if (!user) return null

  // idle (sign-up holds the sync briefly) and syncing both mean "not ready yet".
  const convLoading = sync.state !== 'error' && !convLoaded && !convError
  const sidebarError =
    sync.state === 'error' ? "Chats can't load until the backend sign-in works." : convError

  const active = conversations.find((c) => c._id === activeId) ?? null
  const messages = activeId ? (messagesById[activeId] ?? []) : []
  const loadError = activeId ? (loadErrors[activeId] ?? null) : null
  const loadingMessages = activeId !== null && !(activeId in messagesById) && !loadError
  const thinking = activeId !== null && pending.includes(activeId)

  function appendMessage(conversationId: string, message: ChatMessage) {
    setMessagesById((all) => ({ ...all, [conversationId]: [...(all[conversationId] ?? []), message] }))
  }

  function loadMessages(id: string) {
    setLoadErrors((all) => {
      const rest = { ...all }
      delete rest[id]
      return rest
    })
    getMessages(id)
      .then((list) => setMessagesById((all) => ({ ...all, [id]: list })))
      .catch((err) => setLoadErrors((all) => ({ ...all, [id]: describeChatError(err) })))
  }

  function selectConversation(id: string) {
    if (id !== activeId) setArtifact(null)
    setActiveId(id)
    setNotice(null)
    if (!(id in messagesById)) loadMessages(id)
  }

  function newChat() {
    setActiveId(null)
    setArtifact(null)
    setNotice(null)
  }

  async function renameConversation(id: string, title: string) {
    try {
      const updated = await updateConversation(id, title)
      setConversations((list) => moveToTop(list, id, updated))
    } catch (err) {
      setNotice(`Couldn't rename the chat: ${describeChatError(err)}`)
    }
  }

  async function send(text: string, agent: AgentChoice = 'auto', attachments: Attachment[] = []) {
    // No text but files attached: the same default question the backend uses.
    const prompt =
      text.trim() ||
      (attachments.some((a) => a.content_type === 'application/pdf')
        ? 'Summarize this document.'
        : attachments.length
          ? 'Describe this image.'
          : '')
    if (!prompt) return
    if (!backendReady) return // suggestions bypass the disabled composer
    setNotice(null)

    // 1. First message of a new chat: create the conversation now.
    let conversation = active
    if (!conversation) {
      // A double click (or Enter + click) must not create two chats.
      if (creatingRef.current) return
      creatingRef.current = true
      setCreating(true)
      try {
        conversation = await createConversation()
      } catch (err) {
        setNotice(`Couldn't start a new chat: ${describeChatError(err)}`)
        return
      } finally {
        creatingRef.current = false
        setCreating(false)
      }
      const created = conversation
      setConversations((list) => [created, ...list])
      setMessagesById((all) => ({ ...all, [created._id]: [] }))
      setActiveId(created._id)
    }
    const id = conversation._id

    // 2. Show the prompt right away and move the chat to the top.
    const userMessageId = localId()
    appendMessage(id, {
      _id: userMessageId,
      role: 'user',
      content: messageContent(prompt, attachments),
      request: { prompt, agent, attachments },
    })

    // 3. Still "New Chat"? Name it after the first prompt.
    if (conversation.title === DEFAULT_TITLE) {
      const title = titleFromPrompt(text.trim() || attachments[0]?.name || prompt)
      setConversations((list) => moveToTop(list, id, { title }))
      updateConversation(id, title).catch(() => {
        // Not critical: the chat just keeps "New Chat" on the server.
      })
    } else {
      setConversations((list) => moveToTop(list, id))
    }

    // 4. Ask the agent (it saves both messages in the chat service).
    await runAgent(id, userMessageId, prompt, agent, attachments, false)
  }

  /** Ask the agent for the answer to one user message; on failure, show the
   *  error under that message (with a Retry button). */
  async function runAgent(
    id: string,
    userMessageId: string,
    prompt: string,
    agent: AgentChoice,
    attachments: Attachment[],
    retry: boolean,
  ) {
    setPending((list) => [...list, id])
    try {
      const answer = await askAgent(id, prompt, agent, attachments, retry)
      appendMessage(id, { _id: localId(), role: 'assistant', content: answer })
      // A coding answer: show its code in the artifact panel right away
      // (only if the user is still looking at this chat).
      const [first] = extractArtifacts(answer)
      if (first && activeIdRef.current === id) setArtifact(first)
    } catch (err) {
      const error = describeChatError(err)
      setMessagesById((all) => ({
        ...all,
        [id]: (all[id] ?? []).map((m) => (m._id === userMessageId ? { ...m, error } : m)),
      }))
    } finally {
      setPending((list) => list.filter((p) => p !== id))
    }
  }

  /** The Retry button: the same question again (same text, chip and files).
   *  After a page refresh the chip isn't known any more, so it's Auto. */
  async function retry(messageId: string) {
    if (!activeId || !backendReady || pending.includes(activeId)) return
    const id = activeId
    const message = (messagesById[id] ?? []).find((m) => m._id === messageId)
    if (!message) return
    const parsed = parseUserContent(message.content)
    const request = message.request ?? { prompt: parsed.text, agent: 'auto' as AgentChoice, attachments: parsed.attachments }
    if (!request.prompt) return
    setMessagesById((all) => ({
      ...all,
      [id]: (all[id] ?? []).map((m) => (m._id === messageId ? { ...m, error: undefined } : m)),
    }))
    await runAgent(id, messageId, request.prompt, request.agent, request.attachments, true)
  }

  return (
    <SidebarProvider>
      <ChatSidebar
        conversations={conversations}
        loading={convLoading}
        error={sidebarError}
        activeId={activeId}
        user={user}
        onNewChat={newChat}
        onSelect={selectConversation}
        onRename={renameConversation}
        onSignOut={signOut}
      />

      <SidebarInset className="h-svh flex-row overflow-hidden">
        <ArtifactContext.Provider value={artifactContext}>
          {/* chat column */}
          <div className="flex min-w-0 flex-1 flex-col">
            <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3">
              <SidebarTrigger />
              <Separator orientation="vertical" className="mr-1 data-[orientation=vertical]:h-4" />
              <h2 className="truncate text-sm font-medium">{active?.title ?? 'New chat'}</h2>
            </header>

            {sync.state === 'error' && (
              <div className="mx-auto w-full max-w-3xl px-4 pt-4">
                <Alert>
                  <TriangleAlert />
                  <AlertDescription>Backend sign-in failed: {sync.message}</AlertDescription>
                  <AlertAction>
                    <Button size="sm" variant="outline" onClick={resync}>
                      Try again
                    </Button>
                  </AlertAction>
                </Alert>
              </div>
            )}

            <MessageList
              messages={messages}
              loading={loadingMessages}
              loadError={loadError}
              thinking={thinking || creating}
              disabled={!backendReady || creating}
              onSuggest={send}
              onRetry={retry}
            />

            {notice && (
              <div className="mx-auto w-full max-w-3xl px-4">
                <Alert variant="destructive">
                  <AlertCircle />
                  <AlertDescription>{notice}</AlertDescription>
                  <AlertAction>
                    <Button size="sm" variant="ghost" onClick={() => setNotice(null)}>
                      Dismiss
                    </Button>
                  </AlertAction>
                </Alert>
              </div>
            )}

            <Composer
              disabled={!backendReady || creating || thinking || loadingMessages || loadError !== null}
              onSend={send}
            />
          </div>

          {/* right-hand artifact panel; key resets its tabs when the artifact changes */}
          {artifact && <ArtifactPanel key={artifact.id} artifact={artifact} onClose={() => setArtifact(null)} />}
        </ArtifactContext.Provider>
      </SidebarInset>
    </SidebarProvider>
  )
}
