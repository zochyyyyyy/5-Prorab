import { useEffect, useState } from 'react'
import { getApiMode, onApiModeChange, recheckApiMode, type ApiMode } from '../api/client'

function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains('dark'))
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    try {
      localStorage.setItem('theme', dark ? 'dark' : 'light')
    } catch {
      // storage unavailable
    }
  }, [dark])
  return [dark, setDark] as const
}

export function Header() {
  const [mode, setMode] = useState<ApiMode | null>(null)
  const [dark, setDark] = useTheme()

  useEffect(() => {
    getApiMode().then(setMode)
    return onApiModeChange(setMode)
  }, [])

  return (
    <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-950/80">
      <div className="mx-auto flex max-w-[1600px] items-center justify-between gap-4 px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-600 font-bold text-white">
            P
          </div>
          <div>
            <h1 className="text-lg leading-tight font-semibold">Prorab</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Make It Disappear – documents in, ready result out
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {mode && (
            <button
              type="button"
              onClick={() => recheckApiMode().then(setMode)}
              title="Click to re-check backend"
              className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                mode === 'live'
                  ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'
                  : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
              }`}
            >
              {mode === 'live' ? '● Backend live' : '● Mock data'}
            </button>
          )}
          <button
            type="button"
            onClick={() => setDark(!dark)}
            aria-label="Toggle dark mode"
            className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-sm hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
          >
            {dark ? '☀️' : '🌙'}
          </button>
        </div>
      </div>
    </header>
  )
}
