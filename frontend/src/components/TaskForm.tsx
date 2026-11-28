import { Card, SectionTitle, Spinner } from './ui'

const EXAMPLES = [
  'Prepare a reimbursement request',
  'Summarize the contract obligations and deadlines',
  'Fill in a travel expense report',
]

interface Props {
  task: string
  onTaskChange: (task: string) => void
  onAnalyze: () => void
  loading: boolean
  documentCount: number
}

export function TaskForm({ task, onTaskChange, onAnalyze, loading, documentCount }: Props) {
  const disabled = loading || !task.trim() || documentCount === 0

  return (
    <Card>
      <SectionTitle>Task</SectionTitle>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!disabled) onAnalyze()
        }}
      >
        <textarea
          value={task}
          onChange={(e) => onTaskChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !disabled) onAnalyze()
          }}
          rows={3}
          placeholder="What should be prepared from these documents?"
          className="w-full resize-y rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-950"
        />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => onTaskChange(ex)}
                className="rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-600 hover:border-indigo-400 hover:text-indigo-600 dark:border-slate-700 dark:text-slate-300"
              >
                {ex}
              </button>
            ))}
          </div>
          <button
            type="submit"
            disabled={disabled}
            title={documentCount === 0 ? 'Upload at least one document' : 'Ctrl+Enter'}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading && <Spinner />}
            {loading ? 'Analyzing…' : 'Analyze'}
          </button>
        </div>
      </form>
    </Card>
  )
}
