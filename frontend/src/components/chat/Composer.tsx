import { useRef, useState } from 'react'
import {
  ArrowUp,
  Code,
  FileText,
  Globe,
  Image,
  MessageSquare,
  Presentation,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import type { AgentChoice } from '@/lib/chatApi'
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

interface ComposerProps {
  disabled: boolean
  /** `agent` = the selected chip ("auto" = the backend router decides). */
  onSend: (prompt: string, agent: AgentChoice) => void
}

export function Composer({ disabled, onSend }: ComposerProps) {
  const [value, setValue] = useState('')
  const [agent, setAgent] = useState<AgentChoice>('auto')
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const canSend = !disabled && value.trim().length > 0

  function send() {
    if (!canSend) return
    onSend(value.trim(), agent)
    setValue('')
  }

  return (
    <form
      className="mx-auto w-full max-w-3xl shrink-0 px-4 pt-2 pb-4"
      onSubmit={(e) => {
        e.preventDefault()
        send()
      }}
    >
      {/* One panel: agent chips, then the text, then a slim bar with the hint
          and send button. Clicking empty space in the panel focuses the text. */}
      <div
        className="flex cursor-text flex-col gap-3 rounded-3xl border bg-card p-3 shadow-sm transition-[border-color,box-shadow] focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/20"
        onMouseDown={(e) => {
          if (!(e.target as HTMLElement).closest('button, textarea')) {
            e.preventDefault()
            inputRef.current?.focus()
          }
        }}
      >
        <div
          role="radiogroup"
          aria-label="Agent"
          className="no-scrollbar -mx-3 flex gap-2 overflow-x-auto px-3"
        >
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

        <Textarea
          ref={inputRef}
          value={value}
          rows={1}
          placeholder="Ask anything…"
          aria-label="Message"
          className="max-h-56 min-h-7 resize-none rounded-none border-0 bg-transparent px-1 py-0 text-[15px] shadow-none focus-visible:ring-0 dark:bg-transparent"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            // Enter sends, Shift+Enter adds a new line (skip while an IME is composing).
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send()
            }
          }}
        />

        <div className="flex items-center gap-3 pl-1">
          <span className="hidden text-xs text-muted-foreground select-none sm:inline">
            Shift + Enter for a new line
          </span>
          <Button
            type="submit"
            size="icon"
            className="ml-auto rounded-full"
            disabled={!canSend}
            aria-label="Send message"
          >
            <ArrowUp className="size-4" strokeWidth={2.5} />
          </Button>
        </div>
      </div>
    </form>
  )
}
