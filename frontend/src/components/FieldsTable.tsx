import type { ExtractedField } from '../api/types'
import { Card, SectionTitle } from './ui'

function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100)
  const color = pct >= 85 ? 'bg-emerald-500' : pct >= 60 ? 'bg-amber-500' : 'bg-red-500'
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
        <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-slate-500 tabular-nums">{pct}%</span>
    </div>
  )
}

interface Props {
  fields: ExtractedField[]
  docName: (id: string) => string
}

export function FieldsTable({ fields, docName }: Props) {
  return (
    <Card>
      <SectionTitle aside={<span className="text-xs text-slate-400">{fields.length}</span>}>
        Extracted fields
      </SectionTitle>
      {fields.length === 0 ? (
        <p className="text-sm text-slate-500">No fields extracted.</p>
      ) : (
        <div className="-mx-4 overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-sm">
            <thead className="text-xs text-slate-500 uppercase">
              <tr className="border-b border-slate-200 dark:border-slate-800">
                <th className="px-4 py-2 font-medium">Field</th>
                <th className="px-4 py-2 font-medium">Value</th>
                <th className="px-4 py-2 font-medium">Source</th>
                <th className="px-4 py-2 font-medium">Confidence</th>
              </tr>
            </thead>
            <tbody>
              {fields.map((f, i) => (
                <tr
                  key={`${f.name}-${i}`}
                  className="border-b border-slate-100 last:border-0 dark:border-slate-800/60"
                >
                  <td className="px-4 py-2 font-mono text-xs text-slate-600 dark:text-slate-300">
                    {f.name}
                  </td>
                  <td className="px-4 py-2 font-medium">{f.value}</td>
                  <td className="max-w-[200px] truncate px-4 py-2 text-slate-500" title={f.source}>
                    {docName(f.source)}
                  </td>
                  <td className="px-4 py-2">
                    <ConfidenceBar value={f.confidence} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
