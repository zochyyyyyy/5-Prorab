import type { MissingItem } from '../api/types'
import { Card, SectionTitle } from './ui'

interface Props {
  missing: MissingItem[]
  onAnswer: (item: MissingItem) => void
}

export function MissingList({ missing, onAnswer }: Props) {
  return (
    <Card>
      <SectionTitle aside={<span className="text-xs text-slate-400">{missing.length}</span>}>
        Missing data
      </SectionTitle>
      {missing.length === 0 ? (
        <p className="text-sm text-emerald-600 dark:text-emerald-400">
          ✓ Nothing missing – the result is complete.
        </p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1 2xl:grid-cols-2">
          {missing.map((m, i) => (
            <li
              key={`${m.name}-${i}`}
              className="flex flex-col gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 dark:border-amber-900/60 dark:bg-amber-950/30"
            >
              <div className="flex items-center gap-2">
                <span aria-hidden>⚠️</span>
                <span className="font-mono text-xs font-semibold text-amber-900 dark:text-amber-200">
                  {m.name}
                </span>
              </div>
              <p className="text-sm font-medium">{m.question}</p>
              <p className="text-xs text-slate-600 dark:text-slate-400">{m.reason}</p>
              <button
                type="button"
                onClick={() => onAnswer(m)}
                className="mt-auto self-start rounded-lg bg-amber-600 px-3 py-1 text-xs font-semibold text-white hover:bg-amber-500"
              >
                Answer in chat
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
