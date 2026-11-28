import { useEffect, useRef, useState, type RefObject } from 'react'
import type { ChatMessage } from '../api/types'
import { Markdown } from './Markdown'
import { Card, ErrorNote, SectionTitle, Spinner } from './ui'

interface Props {
  messages: ChatMessage[]
  sending: boolean
  error: string | null
  onSend: (text: string) => void
  onClear: () => void
  inputRef: RefObject<HTMLTextAreaElement | null>
}

export function ChatPanel({ messages, sending, error, onSend, onClear, inputRef }: Props) {
  const [text, setText] = useState('')
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [messages, sending])

  const submit = () => {
    const value = text.trim()
    if (!value || sending) return
    onSend(value)
    setText('')
  }

  return (
    <Card className="flex h-[70vh] flex-col xl:h-[calc(100vh-6.5rem)]">
      <SectionTitle
        aside={
          messages.length > 0 && (
            <button
              type="button"
              onClick={onClear}
              className="text-xs text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
            >
              Clear
            </button>
          )
        }
      >
        Chat
      </SectionTitle>

      <div className="-mx-1 flex-1 space-y-3 overflow-y-auto px-1">
        {messages.length === 0 && (
          <p className="pt-8 text-center text-sm text-slate-500">
            Ask follow-up questions or fill in missing data here.
          </p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${
                m.role === 'user'
                  ? 'rounded-br-sm bg-indigo-600 text-white'
                  : 'rounded-bl-sm bg-slate-100 dark:bg-slate-800'
              }`}
            >
              {m.role === 'user' ? (
                <p className="whitespace-pre-wrap">{m.content}</p>
              ) : (
                <Markdown>{m.content}</Markdown>
              )}
            </div>
          </div>
        ))}
        {sending && (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Spinner /> Thinking…
          </div>
        )}
        <div ref={endRef} />
      </div>

      {error && (
        <div className="mt-2">
          <ErrorNote message={error} />
        </div>
      )}

      <form
        className="mt-3 flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <textarea
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              submit()
            }
          }}
          rows={2}
          placeholder="Type a message… (Enter to send)"
          className="flex-1 resize-none rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 dark:border-slate-700 dark:bg-slate-950"
        />
        <button
          type="submit"
          disabled={sending || !text.trim()}
          className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </Card>
  )
}
