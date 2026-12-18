import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import Markdown, { type Components } from 'react-markdown'
import rehypeHighlight from 'rehype-highlight'
import remarkGfm from 'remark-gfm'
import {
  AlertCircle,
  Check,
  Copy,
  Download,
  ExternalLink,
  FileCode2,
  FileText,
  FolderCode,
  ImageOff,
  Maximize2,
  PanelRightOpen,
  Presentation,
  RotateCcw,
} from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { fileLabel, languageLabel, lineCount, splitMessage, type Artifact } from '@/lib/artifacts'
import { parseUserContent, type AgentChoice, type Attachment, type Message } from '@/lib/chatApi'
import { normalizeText } from '@/lib/text'
import { cn } from '@/lib/utils'
import { LogoMark } from '../LogoMark'
import { useArtifacts } from './artifact-context'

/** A message as the UI shows it: from the backend, or added locally while sending. */
export type ChatMessage = Pick<Message, '_id' | 'role' | 'content'> & {
  error?: string
  /** What was sent with a user message in this session (agent chip + files), for Retry. */
  request?: { prompt: string; agent: AgentChoice; attachments: Attachment[] }
}

const SUGGESTIONS = [
  { title: 'Explain a concept', prompt: 'Explain how LangGraph routing works' },
  { title: 'Write some code', prompt: 'Write a Python function to reverse a linked list' },
  { title: 'Catch up on news', prompt: 'What is the latest news in AI?' },
  { title: 'Get advice', prompt: 'Give me 3 tips for writing clean React code' },
]

// ---- markdown rendering ----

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

type HastChild = { type: string; tagName?: string; value?: string; properties?: { src?: unknown } }

/** The images of a paragraph that holds only images, else null. */
function onlyImages(node: unknown): HastChild[] | null {
  const children = (node as { children?: HastChild[] })?.children
  if (!children?.length) return null
  const ok = children.every(
    (c) => (c.type === 'element' && c.tagName === 'img') || (c.type === 'text' && !c.value?.trim()),
  )
  return ok ? children.filter((c) => c.type === 'element') : null
}

/** Images made by the image agent live in our S3 bucket, served via this route. */
const MEDIA_PREFIX = '/api/agent/media/'
const isGenerated = (src: unknown) => typeof src === 'string' && src.startsWith(MEDIA_PREFIX)

/** A generated image: shown large, with open/download buttons on hover. */
function GeneratedImage({ src, alt }: { src: string; alt?: string }) {
  const [state, setState] = useState<'loading' | 'loaded' | 'error'>('loading')
  if (state === 'error') {
    return (
      <div className="flex aspect-square w-full max-w-md items-center justify-center gap-2 rounded-2xl border border-dashed text-sm text-muted-foreground">
        <ImageOff className="size-4" />
        Image unavailable
      </div>
    )
  }
  return (
    <div className="group/gen relative w-full max-w-md overflow-hidden rounded-2xl border bg-muted shadow-sm">
      {state === 'loading' && <div className="aspect-square w-full animate-pulse bg-muted" />}
      <img
        src={src}
        alt={alt ?? ''}
        onLoad={() => setState('loaded')}
        onError={() => setState('error')}
        className={cn('block h-auto w-full', state === 'loading' && 'absolute inset-0 opacity-0')}
      />
      {state === 'loaded' && (
        <div className="absolute top-2 right-2 flex gap-1 opacity-0 transition-opacity group-hover/gen:opacity-100 focus-within:opacity-100">
          <a
            href={src}
            target="_blank"
            rel="noreferrer"
            aria-label="Open full size"
            title="Open full size"
            className="grid size-8 place-items-center rounded-lg bg-black/55 text-white backdrop-blur hover:bg-black/75"
          >
            <Maximize2 className="size-4" />
          </a>
          <a
            href={`${src}?download=1`}
            aria-label="Download image"
            title="Download"
            className="grid size-8 place-items-center rounded-lg bg-black/55 text-white backdrop-blur hover:bg-black/75"
          >
            <Download className="size-4" />
          </a>
        </div>
      )}
    </div>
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

/** True for a paragraph whose only content is one link to our media route
 *  (a generated PDF): rendered as a card, which can't live inside a <p>. */
function isMediaLinkOnly(node: unknown): boolean {
  const children = (node as { children?: (HastChild & { properties?: { href?: unknown } })[] })?.children
  if (!children?.length) return false
  const elements = children.filter((c) => c.type === 'element')
  const blankText = children.every((c) => c.type !== 'text' || !c.value?.trim())
  return blankText && elements.length === 1 && elements[0].tagName === 'a' && isGenerated(elements[0].properties?.href)
}

/** File types the agents generate. `open`: the browser can show it (PDFs). */
const FILE_KINDS = {
  pdf: { label: 'PDF', icon: FileText, tint: 'bg-red-500/10 text-red-500', open: true },
  pptx: { label: 'PowerPoint', icon: Presentation, tint: 'bg-orange-500/10 text-orange-500', open: false },
} as const

/** A generated file (PDF, PowerPoint) stored in S3: card with open / download. */
function FileCard({ href, name, meta }: { href: string; name: string; meta?: string }) {
  const ext = href.split('?')[0].split('.').pop()?.toLowerCase()
  const kind = ext === 'pptx' ? FILE_KINDS.pptx : FILE_KINDS.pdf
  const Icon = kind.icon
  return (
    <div className="flex w-full max-w-md items-center gap-3 rounded-xl border bg-card p-3 shadow-xs">
      <span className={cn('grid size-11 shrink-0 place-items-center rounded-lg', kind.tint)}>
        <Icon className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{name}</span>
        <span className="block truncate text-xs text-muted-foreground">
          {kind.label}
          {meta ? ` · ${meta}` : ''}
        </span>
      </span>
      {kind.open && (
        <Button asChild variant="ghost" size="icon" aria-label={`Open ${name}`} title="Open">
          <a href={href} target="_blank" rel="noreferrer">
            <ExternalLink />
          </a>
        </Button>
      )}
      <Button asChild variant="outline" size="sm" title="Download">
        <a href={`${href}?download=1`}>
          <Download />
          Download
        </a>
      </Button>
    </div>
  )
}

const markdownComponents: Components = {
  // A paragraph of only images: generated images stacked large, web images
  // (search results) as a gallery grid. Anything else stays a <p>.
  p({ node, children }) {
    if (isMediaLinkOnly(node)) return <div className="not-prose my-4">{children}</div>
    const images = onlyImages(node)
    if (images?.every((img) => isGenerated(img.properties?.src))) {
      return <div className="not-prose my-4 flex flex-col gap-3">{children}</div>
    }
    if (images) {
      return <div className="not-prose my-4 grid grid-cols-2 gap-2 sm:grid-cols-4">{children}</div>
    }
    return <p>{children}</p>
  },
  img({ src, alt }) {
    if (isGenerated(src)) return <GeneratedImage src={src as string} alt={alt} />
    return <WebImage src={typeof src === 'string' ? src : undefined} alt={alt} />
  },
  // Links from the AI open in a new tab. (react-markdown escapes raw HTML by default.)
  a({ href, title, children }) {
    // A generated PDF in our S3 bucket: [Title](/api/agent/media/... "3 pages · 7 KB")
    if (isGenerated(href)) {
      return <FileCard href={href as string} name={typeof children === 'string' ? children : 'Document'} meta={title} />
    }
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
  // Code blocks: small ones inline, big ones as an artifact card (right panel).
  pre: CodeBlock,
}

/** Small code blocks, rendered inline (big ones were split out as artifacts). */
function CodeBlock({ node, children }: { node?: unknown; children?: ReactNode }) {
  const code = nodeText(node).replace(/\n$/, '')
  return (
    <div className="not-prose my-4 overflow-hidden rounded-xl border bg-muted/40">
      <div className="flex items-center justify-between border-b bg-muted/60 py-1 pr-1 pl-4 text-xs text-muted-foreground">
        <span className="lowercase">{codeLanguage(node) ?? 'code'}</span>
        <CopyButton text={code} label="Copy code" />
      </div>
      <pre className="overflow-x-auto p-4 font-mono text-[13px] leading-relaxed">{children}</pre>
    </div>
  )
}

/** A big code block or multi-file project in an answer: opens the right-hand panel. */
function ArtifactCard({ artifact }: { artifact: Artifact }) {
  const { activeId, open } = useArtifacts()
  const isOpen = activeId === artifact.id
  const [first] = artifact.files
  const details =
    artifact.files.length > 1
      ? artifact.files.map(fileLabel).join(' · ')
      : `${languageLabel(first.language)} · ${lineCount(first.code)} lines`
  const Icon = artifact.files.length > 1 ? FolderCode : FileCode2
  return (
    <button
      type="button"
      onClick={() => open(artifact)}
      className={cn(
        'not-prose my-4 flex w-full cursor-pointer items-center gap-3 rounded-xl border bg-card p-3 text-left shadow-xs transition-colors outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50',
        isOpen && 'border-primary/50 bg-primary/5',
      )}
    >
      <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
        <Icon className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{artifact.title}</span>
        <span className="block truncate text-xs text-muted-foreground">{details}</span>
      </span>
      <span
        className={cn(
          'inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium',
          isOpen ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground',
        )}
      >
        {isOpen ? 'Open' : 'View'}
        <PanelRightOpen className="size-3.5" />
      </span>
    </button>
  )
}

/** An AI answer: markdown, with big code blocks / projects as artifact cards. */
function AssistantContent({ content }: { content: string }) {
  const segments = useMemo(() => splitMessage(content), [content])
  return (
    <>
      {segments.map((segment, i) =>
        segment.type === 'artifact' ? (
          <ArtifactCard key={segment.artifact.id} artifact={segment.artifact} />
        ) : (
          <Markdown key={i} remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]} components={markdownComponents}>
            {segment.text}
          </Markdown>
        ),
      )}
    </>
  )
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

// ---- user messages ----

/** A saved user message: text + attachments (see chatApi.messageContent). */
function UserContent({ content }: { content: string }) {
  const { text, attachments } = useMemo(() => parseUserContent(content), [content])
  const files = attachments.map((a) => ({
    kind: a.content_type === 'application/pdf' ? 'pdf' : 'image',
    name: a.name,
    src: `/api/agent/media/${a.key}`,
  }))
  return (
    <>
      {files.length > 0 && (
        <div className="mb-2 flex max-w-[85%] flex-wrap items-start justify-end gap-2">
          {files.map((f) =>
            f.kind === 'image' ? (
              <a key={f.src} href={f.src} target="_blank" rel="noreferrer" title={f.name} className="block overflow-hidden rounded-2xl border bg-muted">
                <img src={f.src} alt={f.name} loading="lazy" className="max-h-48 max-w-60 object-cover" />
              </a>
            ) : (
              <a
                key={f.src}
                href={f.src}
                target="_blank"
                rel="noreferrer"
                title={`Open ${f.name}`}
                className="flex max-w-60 items-center gap-2 rounded-xl border bg-card p-2 pr-3 transition-colors hover:bg-accent"
              >
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-red-500/10 text-red-500">
                  <FileText className="size-4" />
                </span>
                <span className="min-w-0 leading-tight">
                  <span className="block truncate text-xs font-medium">{f.name}</span>
                  <span className="block text-[11px] text-muted-foreground">PDF</span>
                </span>
              </a>
            ),
          )}
        </div>
      )}
      {text && (
        <div className="max-w-[85%] rounded-3xl rounded-br-lg bg-muted px-4 py-2.5 text-[15px] leading-relaxed break-words whitespace-pre-wrap">
          {text}
        </div>
      )}
    </>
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
  /** Send a failed (or unanswered) question again. */
  onRetry?: (messageId: string) => void
}

export function MessageList({ messages, loading, loadError, thinking, disabled, onSuggest, onRetry }: MessageListProps) {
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
        {messages.map((m, i) =>
          m.role === 'assistant' ? (
            <div key={m._id} className="group/msg grid grid-cols-[auto_minmax(0,1fr)] gap-4">
              <LogoMark size="sm" />
              <div className="min-w-0 pt-0.5">
                <div className="prose prose-neutral max-w-none text-[15px] leading-7 dark:prose-invert prose-headings:font-semibold prose-headings:tracking-tight prose-a:text-primary prose-code:rounded-md prose-code:bg-muted prose-code:px-1.5 prose-code:py-0.5 prose-code:text-[0.85em] prose-code:font-normal">
                  <AssistantContent content={m.content} />
                </div>
                <div className="mt-2 opacity-60 transition-opacity group-hover/msg:opacity-100 focus-within:opacity-100">
                  <CopyButton text={normalizeText(m.content)} />
                </div>
              </div>
            </div>
          ) : (
            <div key={m._id} className="flex flex-col items-end">
              <UserContent content={m.content} />
              {m.error && (
                <p className="mt-1.5 flex items-center gap-1.5 text-xs text-destructive" role="alert">
                  <AlertCircle className="size-3.5" />
                  {m.error}
                </p>
              )}
              {/* Failed, or left unanswered (e.g. it failed before a page refresh) */}
              {onRetry && !thinking && (m.error || i === messages.length - 1) && (
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  className="mt-1.5"
                  disabled={disabled}
                  onClick={() => onRetry(m._id)}
                >
                  <RotateCcw />
                  Retry
                </Button>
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
