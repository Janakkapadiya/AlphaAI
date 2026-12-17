import { useEffect, useRef, useState } from 'react'
import Markdown, { type Components } from 'react-markdown'
import rehypeHighlight from 'rehype-highlight'
import remarkGfm from 'remark-gfm'
import { AlertCircle, Check, Copy } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import type { Message } from '@/lib/chatApi'
import { LogoMark } from '../LogoMark'

/** A message as the UI shows it: from the backend, or added locally while sending. */
export type ChatMessage = Pick<Message, '_id' | 'role' | 'content'> & { error?: string }

const SUGGESTIONS = [
  { title: 'Explain a concept', prompt: 'Explain how LangGraph routing works' },
  { title: 'Write some code', prompt: 'Write a Python function to reverse a linked list' },
  { title: 'Catch up on news', prompt: 'What is the latest news in AI?' },
  { title: 'Get advice', prompt: 'Give me 3 tips for writing clean React code' },
]

// ---- markdown rendering ----

/** The model (gpt-oss) often uses narrow no-break spaces (U+202F) and
 *  non-breaking hyphens (U+2011). Geist draws U+202F almost zero-width, so
 *  "2 + 2 is 4" looked like "2+2 is4". Use ordinary spaces/hyphens instead. */
function normalizeText(text: string) {
  return text.replace(/[\u202F\u2007\u00A0]/g, ' ').replace(/\u2011/g, '-')
}

/** Plain text of a hast node (react-markdown passes the syntax tree as `node`). */
function nodeText(node: unknown): string {
  if (!node || typeof node !== 'object') return ''
  const n = node as { value?: unknown; children?: unknown[] }
  if (typeof n.value === 'string') return n.value
  return Array.isArray(n.children) ? n.children.map(nodeText).join('') : ''
}

/** "python" from the <code class="hljs language-python"> inside a <pre>. */
function codeLanguage(pre: unknown): string | null {
  const code = (pre as { children?: { properties?: { className?: unknown } }[] })?.children?.[0]
  const classes = code?.properties?.className
  const lang = Array.isArray(classes)
    ? classes.find((c): c is string => typeof c === 'string' && c.startsWith('language-'))
    : undefined
  return lang ? lang.slice('language-'.length) : null
}

/** True for a paragraph that holds only images (the search agent's gallery). */
function isImageOnly(node: unknown): boolean {
  const children = (node as { children?: { type: string; tagName?: string; value?: string }[] })?.children
  if (!children?.length) return false
  return children.every(
    (c) => (c.type === 'element' && c.tagName === 'img') || (c.type === 'text' && !c.value?.trim()),
  )
}

/** A web image: rounded thumbnail that opens the original; hides itself if the link is broken. */
function WebImage({ src, alt }: { src?: string; alt?: string }) {
  const [broken, setBroken] = useState(false)
  if (!src || broken) return null
  return (
    <a
      href={src}
      target="_blank"
      rel="noreferrer"
      title={alt}
      className="group/img block overflow-hidden rounded-xl border bg-muted"
    >
      <img
        src={src}
        alt={alt ?? ''}
        loading="lazy"
        referrerPolicy="no-referrer"
        onError={() => setBroken(true)}
        className="aspect-[4/3] w-full object-cover transition-transform duration-300 group-hover/img:scale-105"
      />
    </a>
  )
}

const markdownComponents: Components = {
  // A paragraph of only images -> gallery grid; anything else stays a <p>.
  p({ node, children }) {
    if (isImageOnly(node)) {
      return <div className="not-prose my-4 grid grid-cols-2 gap-2 sm:grid-cols-4">{children}</div>
    }
    return <p>{children}</p>
  },
  img({ src, alt }) {
    return <WebImage src={typeof src === 'string' ? src : undefined} alt={alt} />
  },
  // Links from the AI open in a new tab. (react-markdown escapes raw HTML by default.)
  a({ href, children }) {
    // Search citations ([1](url)) render as small numbered badges.
    if (typeof children === 'string' && /^\d{1,2}$/.test(children)) {
      return (
        <a
          href={href}
          target="_blank"
          rel="noreferrer"
          title={href}
          className="not-prose mx-0.5 inline-grid h-[18px] min-w-[18px] place-items-center rounded-full bg-muted px-1 align-[2px] text-[11px] font-medium text-muted-foreground no-underline transition-colors hover:bg-primary hover:text-primary-foreground"
        >
          {children}
        </a>
      )
    }
    return (
      <a href={href} target="_blank" rel="noreferrer">
        {children}
      </a>
    )
  },
  // Code blocks: header with the language and a copy button.
  pre({ node, children }) {
    return (
      <div className="not-prose my-4 overflow-hidden rounded-xl border bg-muted/40">
        <div className="flex items-center justify-between border-b bg-muted/60 py-1 pr-1 pl-4 text-xs text-muted-foreground">
          <span className="lowercase">{codeLanguage(node) ?? 'code'}</span>
          <CopyButton text={nodeText(node).replace(/\n$/, '')} label="Copy code" />
        </div>
        <pre className="overflow-x-auto p-4 font-mono text-[13px] leading-relaxed">{children}</pre>
      </div>
    )
  },
}

function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <Button
      type="button"
      variant="ghost"
      size="xs"
      className="text-muted-foreground"
      onClick={async () => {
        await navigator.clipboard.writeText(text)
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      }}
    >
      {copied ? <Check /> : <Copy />}
      {copied ? 'Copied' : label}
    </Button>
  )
}

// ---- list ----

interface MessageListProps {
  messages: ChatMessage[]
  loading: boolean
  loadError: string | null
  thinking: boolean
  disabled: boolean
  onSuggest: (prompt: string) => void
}

export function MessageList({ messages, loading, loadError, thinking, disabled, onSuggest }: MessageListProps) {
  const endRef = useRef<HTMLDivElement>(null)

  // Keep the newest message in view.
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [messages.length, thinking])

  if (loading) {
    return (
      <div className="grid min-h-0 flex-1 place-items-center">
        <div
          className="size-7 animate-spin rounded-full border-3 border-muted border-t-primary"
          role="status"
          aria-label="Loading messages"
        />
      </div>
    )
  }

  if (loadError) {
    return (
      <div className="grid min-h-0 flex-1 place-items-center p-4">
        <Alert variant="destructive" className="max-w-md">
          <AlertCircle />
          <AlertDescription>{loadError}</AlertDescription>
        </Alert>
      </div>
    )
  }

  if (messages.length === 0 && !thinking) {
    return (
      <div className="grid min-h-0 flex-1 place-items-center overflow-y-auto p-4">
        <div className="flex w-full max-w-2xl flex-col items-center text-center">
          <LogoMark size="lg" />
          <h1 className="mt-5 text-2xl font-semibold tracking-tight sm:text-3xl">How can I help you today?</h1>
          <p className="mt-2 max-w-md text-sm text-muted-foreground">
            Ask anything. AlphaAI routes your message to the right agent: chat, search, coding, PDF, slides or
            images.
          </p>
          <div className="mt-8 grid w-full gap-3 sm:grid-cols-2">
            {SUGGESTIONS.map((s) => (
              <button
                key={s.prompt}
                type="button"
                disabled={disabled}
                onClick={() => onSuggest(s.prompt)}
                className="group rounded-xl border bg-card p-4 text-left shadow-xs transition-all outline-none hover:-translate-y-px hover:border-primary/40 hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50 disabled:pointer-events-none disabled:opacity-50"
              >
                <div className="text-sm font-medium">{s.title}</div>
                <div className="mt-0.5 text-sm text-muted-foreground">{s.prompt}</div>
              </button>
            ))}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto" aria-live="polite">
      <div className="mx-auto flex max-w-3xl flex-col gap-8 px-4 py-8">
        {messages.map((m) =>
          m.role === 'assistant' ? (
            <div key={m._id} className="group/msg grid grid-cols-[auto_minmax(0,1fr)] gap-4">
              <LogoMark size="sm" />
              <div className="min-w-0 pt-0.5">
                <div className="prose prose-neutral max-w-none text-[15px] leading-7 dark:prose-invert prose-headings:font-semibold prose-headings:tracking-tight prose-a:text-primary prose-code:rounded-md prose-code:bg-muted prose-code:px-1.5 prose-code:py-0.5 prose-code:text-[0.85em] prose-code:font-normal">
                  <Markdown
                    remarkPlugins={[remarkGfm]}
                    rehypePlugins={[rehypeHighlight]}
                    components={markdownComponents}
                  >
                    {normalizeText(m.content)}
                  </Markdown>
                </div>
                <div className="mt-2 opacity-60 transition-opacity group-hover/msg:opacity-100 focus-within:opacity-100">
                  <CopyButton text={normalizeText(m.content)} />
                </div>
              </div>
            </div>
          ) : (
            <div key={m._id} className="flex flex-col items-end">
              <div className="max-w-[85%] rounded-3xl rounded-br-lg bg-muted px-4 py-2.5 text-[15px] leading-relaxed break-words whitespace-pre-wrap">
                {m.content}
              </div>
              {m.error && (
                <p className="mt-1.5 flex items-center gap-1.5 text-xs text-destructive" role="alert">
                  <AlertCircle className="size-3.5" />
                  {m.error}
                </p>
              )}
            </div>
          ),
        )}

        {thinking && (
          <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-4">
            <LogoMark size="sm" />
            <div className="flex items-center gap-1.5 pt-1" role="status" aria-label="AlphaAI is thinking">
              <span className="thinking-dot size-1.5 rounded-full bg-muted-foreground" />
              <span className="thinking-dot size-1.5 rounded-full bg-muted-foreground" />
              <span className="thinking-dot size-1.5 rounded-full bg-muted-foreground" />
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>
    </div>
  )
}
