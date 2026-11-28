import { useState } from 'react'
import { Markdown } from './Markdown'
import { Card, SectionTitle } from './ui'

export function ResultView({ result }: { result: string }) {
  const [copied, setCopied] = useState(false)

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(result)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // clipboard not available
    }
  }

  return (
    <Card>
      <SectionTitle
        aside={
          <button
            type="button"
            onClick={copy}
            className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            {copied ? 'Copied ✓' : 'Copy markdown'}
          </button>
        }
      >
        Prepared result
      </SectionTitle>
      <Markdown>{result}</Markdown>
    </Card>
  )
}
