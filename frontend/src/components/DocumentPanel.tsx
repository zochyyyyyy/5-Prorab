import { useRef, useState, type DragEvent } from 'react'
import type { DocumentInfo } from '../api/types'
import { Card, ErrorNote, SectionTitle, Spinner } from './ui'

const ACCEPT = '.pdf,.txt,.md,.docx'

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

interface Props {
  documents: DocumentInfo[]
  uploading: boolean
  error: string | null
  onUpload: (files: File[]) => void
  onDelete: (id: string) => void
}

export function DocumentPanel({ documents, uploading, error, onUpload, onDelete }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const handleFiles = (list: FileList | null) => {
    const files = Array.from(list ?? [])
    if (files.length) onUpload(files)
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    handleFiles(e.dataTransfer.files)
  }

  return (
    <Card>
      <SectionTitle aside={<span className="text-xs text-slate-400">{documents.length}</span>}>
        Documents
      </SectionTitle>

      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex cursor-pointer flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed px-4 py-6 text-center transition ${
          dragging
            ? 'border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40'
            : 'border-slate-300 hover:border-indigo-400 dark:border-slate-700'
        }`}
      >
        {uploading ? (
          <Spinner className="h-6 w-6 text-indigo-600" />
        ) : (
          <span className="text-2xl" aria-hidden>
            📄
          </span>
        )}
        <span className="text-sm font-medium">
          {uploading ? 'Uploading…' : 'Drop files here or click to browse'}
        </span>
        <span className="text-xs text-slate-500">PDF, TXT, MD, DOCX</span>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPT}
          className="hidden"
          onChange={(e) => {
            handleFiles(e.target.files)
            e.target.value = ''
          }}
        />
      </div>

      {error && (
        <div className="mt-3">
          <ErrorNote message={error} />
        </div>
      )}

      <ul className="mt-3 space-y-2">
        {documents.length === 0 && (
          <li className="py-2 text-center text-sm text-slate-500">No documents yet.</li>
        )}
        {documents.map((doc) => (
          <li
            key={doc.id}
            className="group flex items-center gap-3 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800"
          >
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-slate-100 text-[10px] font-bold text-slate-600 uppercase dark:bg-slate-800 dark:text-slate-300">
              {doc.name.split('.').pop()?.slice(0, 4)}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium" title={doc.name}>
                {doc.name}
              </p>
              <p className="text-xs text-slate-500">
                {formatBytes(doc.size)} · {doc.chars.toLocaleString()} chars · {doc.id}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onDelete(doc.id)}
              aria-label={`Delete ${doc.name}`}
              className="rounded-md p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950"
            >
              ✕
            </button>
          </li>
        ))}
      </ul>
    </Card>
  )
}
