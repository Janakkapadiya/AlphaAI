import { normalizeText } from './text'

/** One file of an artifact. `name` comes from the fence (```html index.html) or a
 *  first-line comment (# app.py); null for an unnamed snippet. */
export interface ArtifactFile {
  name: string | null
  language: string | null
  code: string
}

/** What the right-hand panel shows: one big code block, or a multi-file project. */
export interface Artifact {
  id: string
  title: string
  files: ArtifactFile[]
}

/** A message split into plain markdown and artifact cards, in order. */
export type MessageSegment = { type: 'markdown'; text: string } | { type: 'artifact'; artifact: Artifact }

/** A single unnamed code block needs at least this many lines to become an artifact. */
export const ARTIFACT_MIN_LINES = 8

const LANGUAGE_LABELS: Record<string, string> = {
  html: 'HTML', css: 'CSS', js: 'JavaScript', javascript: 'JavaScript', jsx: 'JSX',
  ts: 'TypeScript', typescript: 'TypeScript', tsx: 'TSX', py: 'Python', python: 'Python',
  json: 'JSON', bash: 'Shell', sh: 'Shell', shell: 'Shell', sql: 'SQL', java: 'Java', go: 'Go',
  rust: 'Rust', c: 'C', cpp: 'C++', csharp: 'C#', cs: 'C#', php: 'PHP', ruby: 'Ruby',
  kotlin: 'Kotlin', swift: 'Swift', yaml: 'YAML', yml: 'YAML', markdown: 'Markdown', xml: 'XML',
}

const EXTENSIONS: Record<string, string> = {
  html: 'html', css: 'css', js: 'js', javascript: 'js', jsx: 'jsx', ts: 'ts', typescript: 'ts',
  tsx: 'tsx', py: 'py', python: 'py', json: 'json', bash: 'sh', sh: 'sh', shell: 'sh', sql: 'sql',
  java: 'java', go: 'go', rust: 'rs', c: 'c', cpp: 'cpp', csharp: 'cs', cs: 'cs', php: 'php',
  ruby: 'rb', kotlin: 'kt', swift: 'swift', yaml: 'yaml', yml: 'yaml', markdown: 'md', xml: 'xml',
}

export function languageLabel(language: string | null) {
  if (!language) return 'Code'
  return LANGUAGE_LABELS[language.toLowerCase()] ?? language.charAt(0).toUpperCase() + language.slice(1)
}

export function lineCount(code: string) {
  return code.split('\n').length
}

const FILE_NAME = /^[\w.-]+\.\w+$/

/** A file name in a first-line comment: `# app.py`, `// index.js`, `<!-- index.html -->`. */
function nameFromComment(code: string): string | null {
  const first = code.split('\n', 1)[0]
  const match = /^\s*(?:#|\/\/|<!--|\/\*|--)\s*([\w./-]+\.\w+)\s*(?:-->|\*\/)?\s*$/.exec(first)
  return match ? match[1].split('/').pop()! : null
}

export function fileLabel(file: ArtifactFile) {
  return file.name ?? `${languageLabel(file.language)} code`
}

export function isHtml(file: ArtifactFile) {
  return file.language?.toLowerCase() === 'html' || /\.html?$/i.test(file.name ?? '')
}

export function downloadName(file: ArtifactFile) {
  return file.name ?? `alphaai-artifact.${EXTENSIONS[file.language?.toLowerCase() ?? ''] ?? 'txt'}`
}

function hash(text: string) {
  let h = 5381
  for (let i = 0; i < text.length; i++) h = ((h << 5) + h + text.charCodeAt(i)) | 0
  return (h >>> 0).toString(36)
}

function makeArtifact(files: ArtifactFile[]): Artifact {
  let title: string
  if (files.length > 1) title = files.some(isHtml) ? 'Website' : `${files.length} files`
  else if (files[0].name) title = files[0].name
  else title = isHtml(files[0]) ? 'HTML page' : `${languageLabel(files[0].language)} code`
  return { id: hash(files.map((f) => `${f.name}\n${f.code}`).join('\u0000')), title, files }
}

interface Block {
  start: number // first line (the opening fence)
  end: number // last line (the closing fence)
  file: ArtifactFile
}

/** Top-level fenced code blocks (``` or ~~~, any length, up to 3 spaces indent). */
function findBlocks(lines: string[]): Block[] {
  const blocks: Block[] = []
  for (let i = 0; i < lines.length; i++) {
    const open = /^ {0,3}(`{3,}|~{3,})\s*([\w+#.-]*)\s*([^\s`]*)/.exec(lines[i])
    if (!open) continue
    const fence = open[1]
    let j = i + 1
    for (; j < lines.length; j++) {
      const close = lines[j].trim()
      if (close.length >= fence.length && close === fence[0].repeat(close.length)) break
    }
    const code = lines.slice(i + 1, j).join('\n')
    const metaName = FILE_NAME.test(open[3]) ? open[3] : null
    blocks.push({
      start: i,
      end: Math.min(j, lines.length - 1),
      file: { name: metaName ?? nameFromComment(code), language: open[2] || null, code },
    })
    i = j
  }
  return blocks
}

/** Split an answer into markdown and artifacts:
 *  - consecutive blocks that all have file names -> one multi-file artifact
 *  - any other block with ARTIFACT_MIN_LINES+ lines -> a one-file artifact
 *  - smaller blocks stay in the markdown (rendered inline). */
export function splitMessage(markdown: string): MessageSegment[] {
  const lines = normalizeText(markdown).split('\n')
  const blocks = findBlocks(lines)
  const segments: MessageSegment[] = []
  let cursor = 0 // first line not yet emitted

  const pushMarkdown = (from: number, to: number) => {
    const text = lines.slice(from, to).join('\n')
    if (text.trim()) segments.push({ type: 'markdown', text })
  }

  for (let b = 0; b < blocks.length; b++) {
    // A run of named blocks with only blank lines between them = one project.
    let last = b
    if (blocks[b].file.name) {
      while (
        last + 1 < blocks.length &&
        blocks[last + 1].file.name &&
        lines.slice(blocks[last].end + 1, blocks[last + 1].start).every((l) => !l.trim())
      ) {
        last++
      }
    }
    const run = blocks.slice(b, last + 1)
    const isProject = run.length > 1
    if (!isProject && lineCount(run[0].file.code) < ARTIFACT_MIN_LINES) continue // stays inline

    pushMarkdown(cursor, run[0].start)
    segments.push({ type: 'artifact', artifact: makeArtifact(run.map((r) => r.file)) })
    cursor = run[run.length - 1].end + 1
    b = last
  }
  pushMarkdown(cursor, lines.length)
  return segments
}

export function extractArtifacts(markdown: string): Artifact[] {
  return splitMessage(markdown).flatMap((s) => (s.type === 'artifact' ? [s.artifact] : []))
}

// ---- preview ----

const escapeForTag = (code: string, tag: string) => code.replace(new RegExp(`</${tag}`, 'gi'), `<\\/${tag}`)
const fileRef = (name: string) => `["'](?:\\./)?${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}["']`

/** One HTML document for the sandboxed preview: the project's CSS and JS files
 *  are put inline where index.html links them (or appended if it doesn't). */
export function buildPreview(artifact: Artifact): string | null {
  const page = artifact.files.find((f) => f.name?.toLowerCase() === 'index.html') ?? artifact.files.find(isHtml)
  if (!page) return null
  let html = page.code

  for (const file of artifact.files) {
    if (file === page || !file.name) continue
    const ext = file.name.split('.').pop()!.toLowerCase()
    if (ext === 'css') {
      const style = `<style>\n${escapeForTag(file.code, 'style')}\n</style>`
      const link = new RegExp(`<link\\b[^>]*href=${fileRef(file.name)}[^>]*>`, 'i')
      if (link.test(html)) html = html.replace(link, () => style)
      else html = /<\/head>/i.test(html) ? html.replace(/<\/head>/i, () => `${style}\n</head>`) : style + html
    } else if (ext === 'js' || ext === 'mjs') {
      const script = `<script>\n${escapeForTag(file.code, 'script')}\n</script>`
      const tag = new RegExp(`<script\\b[^>]*src=${fileRef(file.name)}[^>]*>\\s*</script>`, 'i')
      if (tag.test(html)) html = html.replace(tag, () => script)
      else html = /<\/body>/i.test(html) ? html.replace(/<\/body>/i, () => `${script}\n</body>`) : html + script
    }
  }
  // Model-written image URLs are sometimes made up (404). Hide broken <img>s
  // instead of showing the browser's broken-image icon.
  const hideBroken =
    "<script>addEventListener('error',function(e){var t=e.target;if(t&&t.tagName==='IMG'){t.style.visibility='hidden'}},true)</script>"
  return /<head[^>]*>/i.test(html) ? html.replace(/<head[^>]*>/i, (head) => head + hideBroken) : hideBroken + html
}
