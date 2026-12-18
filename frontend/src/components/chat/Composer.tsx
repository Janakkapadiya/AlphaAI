import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowUp,
  Code,
  FileText,
  Globe,
  Image,
  Loader2,
  MessageSquare,
  Paperclip,
  Presentation,
  X,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import {
  ACCEPTED_FILES,
  MAX_ATTACHMENTS,
  MAX_FILE_BYTES,
  describeChatError,
  uploadFile,
  type AgentChoice,
  type Attachment,
  type UploadedFile,
} from '@/lib/chatApi'
import { cn } from '@/lib/utils'

const AGENTS: { value: AgentChoice; label: string; icon: LucideIcon }[] = [
  { value: 'auto', label: 'Auto', icon: Zap },
  { value: 'chat', label: 'Chat', icon: MessageSquare },
  { value: 'coding', label: 'Coding', icon: Code },
  { value: 'pdf', label: 'PDF', icon: FileText },
  { value: 'ppt', label: 'PPT', icon: Presentation },
  { value: 'vision', label: 'Image', icon: Image },
  { value: 'search', label: 'Search', icon: Globe },
]

/** A file in the composer: uploading right away, so sending is instant. */
interface PendingFile {
  id: string
  name: string
  isImage: boolean
  preview?: string // object URL, images only
  status: 'uploading' | 'done' | 'error'
  uploaded?: UploadedFile
  error?: string
}

interface ComposerProps {
  disabled: boolean
  /** `agent` = the selected chip ("auto" = the backend router decides). */
  onSend: (prompt: string, agent: AgentChoice, attachments: Attachment[]) => void
}

export function Composer({ disabled, onSend }: ComposerProps) {
  const [value, setValue] = useState('')
  const [agent, setAgent] = useState<AgentChoice>('auto')
  const [files, setFiles] = useState<PendingFile[]>([])
  const [dragging, setDragging] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // Free image previews when the composer goes away.
  const filesRef = useRef(files)
  useEffect(() => {
    filesRef.current = files
  }, [files])
  useEffect(() => () => filesRef.current.forEach((f) => f.preview && URL.revokeObjectURL(f.preview)), [])

  const uploading = files.some((f) => f.status === 'uploading')
  const ready = files.filter((f) => f.status === 'done' && f.uploaded)
  const canSend = !disabled && !uploading && (value.trim().length > 0 || ready.length > 0)

  function addFiles(list: FileList | File[]) {
    setNotice(null)
    const accepted = ACCEPTED_FILES.split(',')
    const incoming = Array.from(list)
    const room = MAX_ATTACHMENTS - files.length
    if (incoming.length > room) setNotice(`You can attach up to ${MAX_ATTACHMENTS} files.`)

    for (const file of incoming.slice(0, Math.max(0, room))) {
      if (!accepted.includes(file.type)) {
        setNotice(`${file.name}: only PDFs and images (PNG, JPEG, GIF, WebP) can be attached.`)
        continue
      }
      if (file.size > MAX_FILE_BYTES) {
        setNotice(`${file.name} is larger than 10 MB.`)
        continue
      }
      const isImage = file.type.startsWith('image/')
      const pending: PendingFile = {
        id: crypto.randomUUID(),
        name: file.name,
        isImage,
        preview: isImage ? URL.createObjectURL(file) : undefined,
        status: 'uploading',
      }
      setFiles((all) => [...all, pending])
      uploadFile(file)
        .then((uploaded) =>
          setFiles((all) => all.map((f) => (f.id === pending.id ? { ...f, status: 'done', uploaded } : f))),
        )
        .catch((err) =>
          setFiles((all) =>
            all.map((f) => (f.id === pending.id ? { ...f, status: 'error', error: describeChatError(err) } : f)),
          ),
        )
    }
  }

  function removeFile(id: string) {
    setFiles((all) => {
      const gone = all.find((f) => f.id === id)
      if (gone?.preview) URL.revokeObjectURL(gone.preview)
      return all.filter((f) => f.id !== id)
    })
  }

  function send() {
    if (!canSend) return
    onSend(
      value.trim(),
      agent,
      ready.map((f) => ({ key: f.uploaded!.key, name: f.uploaded!.name, content_type: f.uploaded!.content_type })),
    )
    setValue('')
    files.forEach((f) => f.preview && URL.revokeObjectURL(f.preview))
    setFiles([])
    setNotice(null)
  }

  return (
    <form
      className="mx-auto w-full max-w-3xl shrink-0 px-4 pt-2 pb-4"
      onSubmit={(e) => {
        e.preventDefault()
        send()
      }}
    >
      {/* One panel: agent chips, attachments, the text, then a slim bar with
          attach / hint / send. Clicking empty space in the panel focuses the text.
          Files can also be dropped on it or pasted. */}
      <div
        className={cn(
          'relative flex cursor-text flex-col gap-3 rounded-3xl border bg-card p-3 shadow-sm transition-[border-color,box-shadow] focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/20',
          dragging && 'border-primary ring-3 ring-primary/30',
        )}
        onMouseDown={(e) => {
          if (!(e.target as HTMLElement).closest('button, textarea, a, input')) {
            e.preventDefault()
            inputRef.current?.focus()
          }
        }}
        onDragOver={(e) => {
          if (e.dataTransfer.types.includes('Files')) {
            e.preventDefault()
            setDragging(true)
          }
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false)
        }}
        onDrop={(e) => {
          if (!e.dataTransfer.files.length) return
          e.preventDefault()
          setDragging(false)
          addFiles(e.dataTransfer.files)
        }}
      >
        {dragging && (
          <div className="pointer-events-none absolute inset-0 z-10 grid place-items-center rounded-3xl bg-primary/10 text-sm font-medium text-primary">
            Drop PDFs or images to attach
          </div>
        )}

        <div role="radiogroup" aria-label="Agent" className="no-scrollbar -mx-3 flex gap-2 overflow-x-auto px-3">
          {AGENTS.map(({ value: v, label, icon: Icon }) => {
            const selected = agent === v
            return (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => {
                  setAgent(v)
                  inputRef.current?.focus()
                }}
                className={cn(
                  'inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border px-3 text-sm font-medium transition-all outline-none focus-visible:ring-3 focus-visible:ring-ring/50',
                  selected
                    ? 'brand-gradient border-transparent text-white shadow-md shadow-primary/25'
                    : 'border-border bg-muted/40 text-muted-foreground hover:bg-muted hover:text-foreground',
                )}
              >
                <Icon className="size-4" />
                {label}
              </button>
            )
          })}
        </div>

        {files.length > 0 && (
          <ul aria-label="Attachments" className="flex flex-wrap gap-2">
            {files.map((f) => (
              <AttachmentChip key={f.id} file={f} onRemove={() => removeFile(f.id)} />
            ))}
          </ul>
        )}

        <Textarea
          ref={inputRef}
          value={value}
          rows={1}
          placeholder={files.length ? 'Ask about your files…' : 'Ask anything…'}
          aria-label="Message"
          className="max-h-56 min-h-7 resize-none rounded-none border-0 bg-transparent px-1 py-0 text-[15px] shadow-none focus-visible:ring-0 dark:bg-transparent"
          onChange={(e) => setValue(e.target.value)}
          onPaste={(e) => {
            const pasted = Array.from(e.clipboardData.files)
            if (pasted.length) {
              e.preventDefault()
              addFiles(pasted)
            }
          }}
          onKeyDown={(e) => {
            // Enter sends, Shift+Enter adds a new line (skip while an IME is composing).
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send()
            }
          }}
        />

        {notice && <p className="px-1 text-xs text-destructive">{notice}</p>}

        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_FILES}
            multiple
            hidden
            onChange={(e) => {
              if (e.target.files) addFiles(e.target.files)
              e.target.value = '' // allow picking the same file again
            }}
          />
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="rounded-full text-muted-foreground"
                aria-label="Attach PDFs or images"
                disabled={files.length >= MAX_ATTACHMENTS}
                onClick={() => fileInputRef.current?.click()}
              >
                <Paperclip className="size-4" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Attach PDFs or images</TooltipContent>
          </Tooltip>
          <span className="hidden text-xs text-muted-foreground select-none sm:inline">
            Shift + Enter for a new line
          </span>
          <Button type="submit" size="icon" className="ml-auto rounded-full" disabled={!canSend} aria-label="Send message">
            {uploading ? <Loader2 className="size-4 animate-spin" /> : <ArrowUp className="size-4" strokeWidth={2.5} />}
          </Button>
        </div>
      </div>
    </form>
  )
}

function AttachmentChip({ file, onRemove }: { file: PendingFile; onRemove: () => void }) {
  const detail =
    file.status === 'uploading'
      ? 'Uploading…'
      : file.status === 'error'
        ? file.error
        : file.uploaded?.note
          ? file.uploaded.note
          : file.isImage
            ? 'Image'
            : `PDF${file.uploaded?.pages ? ` · ${file.uploaded.pages} page${file.uploaded.pages === 1 ? '' : 's'}` : ''}`
  const warn = file.status === 'error' || Boolean(file.uploaded?.note)
  return (
    <li
      className={cn(
        'group/chip relative flex max-w-60 items-center gap-2 rounded-xl border bg-muted/40 p-1.5 pr-7',
        file.status === 'error' && 'border-destructive/50',
      )}
      title={detail}
    >
      {file.preview ? (
        <img src={file.preview} alt="" className="size-9 shrink-0 rounded-lg object-cover" />
      ) : (
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-red-500/10 text-red-500">
          <FileText className="size-4" />
        </span>
      )}
      <span className="min-w-0 leading-tight">
        <span className="block truncate text-xs font-medium">{file.name}</span>
        <span className={cn('flex items-center gap-1 truncate text-[11px] text-muted-foreground', warn && 'text-destructive')}>
          {file.status === 'uploading' && <Loader2 className="size-3 shrink-0 animate-spin" />}
          {warn && <AlertTriangle className="size-3 shrink-0" />}
          <span className="truncate">{detail}</span>
        </span>
      </span>
      <button
        type="button"
        onClick={onRemove}
        aria-label={`Remove ${file.name}`}
        className="absolute top-1 right-1 grid size-5 cursor-pointer place-items-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground"
      >
        <X className="size-3" />
      </button>
    </li>
  )
}
