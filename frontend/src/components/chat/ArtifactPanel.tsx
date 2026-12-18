import { useMemo, useState } from 'react'
import Markdown from 'react-markdown'
import rehypeHighlight from 'rehype-highlight'
import { strToU8, zipSync } from 'fflate'
import { Check, Code2, Copy, Download, Eye, FileCode2, FolderDown, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import {
  buildPreview,
  downloadName,
  fileLabel,
  languageLabel,
  lineCount,
  type Artifact,
} from '@/lib/artifacts'
import { cn } from '@/lib/utils'

/** Fence longer than any backtick run in the code, so the code can't close it early. */
function fenced(code: string, language: string | null) {
  const longest = Math.max(2, ...(code.match(/`+/g) ?? []).map((run) => run.length))
  const fence = '`'.repeat(longest + 1)
  return `${fence}${language ?? ''}\n${code}\n${fence}`
}

function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}

function IconAction({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={label} onClick={onClick}>
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  )
}

/** The right-hand "artifact" panel: one big code block, or a multi-file project
 *  with file tabs. Desktop: a column next to the chat. Phone: full screen. */
export function ArtifactPanel({ artifact, onClose }: { artifact: Artifact; onClose: () => void }) {
  const preview = useMemo(() => buildPreview(artifact), [artifact])
  const [view, setView] = useState<'code' | 'preview'>(preview ? 'preview' : 'code')
  const [fileIndex, setFileIndex] = useState(0)
  const [copied, setCopied] = useState(false)
  const file = artifact.files[fileIndex] ?? artifact.files[0]
  const isProject = artifact.files.length > 1
  const totalLines = artifact.files.reduce((n, f) => n + lineCount(f.code), 0)

  async function copy() {
    await navigator.clipboard.writeText(file.code)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  function downloadFile() {
    saveBlob(new Blob([file.code], { type: 'text/plain;charset=utf-8' }), downloadName(file))
  }

  function downloadZip() {
    const zip = zipSync(Object.fromEntries(artifact.files.map((f) => [downloadName(f), strToU8(f.code)])))
    saveBlob(new Blob([zip], { type: 'application/zip' }), 'alphaai-project.zip')
  }

  return (
    <aside
      aria-label="Artifact"
      className="fixed inset-0 z-50 flex flex-col bg-background lg:static lg:z-auto lg:w-[46%] lg:max-w-3xl lg:shrink-0 lg:border-l"
    >
      <header className="flex h-14 shrink-0 items-center gap-3 border-b px-3">
        <span className="hidden size-8 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary sm:grid">
          <FileCode2 className="size-4" />
        </span>
        <div className="min-w-0 flex-1 leading-tight">
          <div className="truncate text-sm font-medium">{artifact.title}</div>
          <div className="truncate text-xs text-muted-foreground">
            {isProject
              ? `${artifact.files.length} files · ${totalLines} lines`
              : `${languageLabel(file.language)} · ${lineCount(file.code)} lines`}
          </div>
        </div>

        {preview && (
          <div role="tablist" className="flex rounded-lg bg-muted p-0.5 text-xs font-medium">
            {(
              [
                ['preview', 'Preview', Eye],
                ['code', 'Code', Code2],
              ] as const
            ).map(([value, label, Icon]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={view === value}
                aria-label={label}
                onClick={() => setView(value)}
                className={cn(
                  'inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md px-2.5 transition-colors',
                  view === value ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <Icon className="size-3.5" />
                {/* icon-only on phones, so the title keeps its room */}
                <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </div>
        )}

        <div className="flex items-center">
          {view === 'code' && (
            <IconAction label={copied ? 'Copied' : `Copy ${fileLabel(file)}`} onClick={copy}>
              {copied ? <Check /> : <Copy />}
            </IconAction>
          )}
          {isProject ? (
            <IconAction label="Download all (.zip)" onClick={downloadZip}>
              <FolderDown />
            </IconAction>
          ) : (
            <IconAction label="Download" onClick={downloadFile}>
              <Download />
            </IconAction>
          )}
          <IconAction label="Close" onClick={onClose}>
            <X />
          </IconAction>
        </div>
      </header>

      {/* file tabs (projects, code view) */}
      {isProject && view === 'code' && (
        <div role="tablist" aria-label="Files" className="no-scrollbar flex shrink-0 gap-1 overflow-x-auto border-b px-3 py-2">
          {artifact.files.map((f, i) => (
            <button
              key={`${f.name}-${i}`}
              type="button"
              role="tab"
              aria-selected={i === fileIndex}
              onClick={() => setFileIndex(i)}
              className={cn(
                'shrink-0 cursor-pointer rounded-md px-2.5 py-1 font-mono text-xs transition-colors',
                i === fileIndex ? 'bg-muted text-foreground' : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground',
              )}
            >
              {fileLabel(f)}
            </button>
          ))}
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-auto">
        {view === 'preview' && preview ? (
          // Sandboxed: scripts run, but without allow-same-origin the page can't
          // touch AlphaAI's cookies, storage or DOM.
          <iframe
            title={`Preview of ${artifact.title}`}
            srcDoc={preview}
            sandbox="allow-scripts allow-forms allow-modals"
            className="size-full bg-white"
          />
        ) : (
          <div className="[&_pre]:min-h-full [&_pre]:p-4 [&_pre]:font-mono [&_pre]:text-[13px] [&_pre]:leading-relaxed">
            <Markdown rehypePlugins={[rehypeHighlight]}>{fenced(file.code, file.language)}</Markdown>
          </div>
        )}
      </div>
    </aside>
  )
}
