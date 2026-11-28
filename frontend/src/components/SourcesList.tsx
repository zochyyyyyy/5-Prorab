import type { SourceQuote } from '../api/types'
import { Card, SectionTitle } from './ui'

interface Props {
  sources: SourceQuote[]
  docName: (id: string) => string
}

export function SourcesList({ sources, docName }: Props) {
  return (
    <Card>
      <SectionTitle aside={<span className="text-xs text-slate-400">{sources.length}</span>}>
        Sources
      </SectionTitle>
      {sources.length === 0 ? (
        <p className="text-sm text-slate-500">No source quotes.</p>
      ) : (
        <ul className="space-y-2">
          {sources.map((s, i) => (
            <li key={`${s.document_id}-${i}`}>
              <blockquote className="border-l-4 border-indigo-400 bg-slate-50 py-2 pr-3 pl-3 text-sm italic dark:bg-slate-800/50">
                “{s.quote}”
              </blockquote>
              <p className="mt-1 pl-4 text-xs text-slate-500">— {docName(s.document_id)}</p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
