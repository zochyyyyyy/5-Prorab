import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { call, type Me } from '../api/account'

type Gate = { state: 'checking' } | { state: 'open' } | { state: 'login' } | { state: 'in'; me: Me }

/** Live backend: log in first. Demo (?demo=1, VITE_USE_MOCK, backend down): straight in. */
export function AuthGate({
  children,
}: {
  children(me: Me | null, logout: () => Promise<void>): ReactNode
}) {
  const [gate, setGate] = useState<Gate>(() =>
    import.meta.env.VITE_USE_MOCK === 'true' ||
    new URLSearchParams(location.search).get('demo') === '1'
      ? { state: 'open' }
      : { state: 'checking' },
  )
  const checking = gate.state === 'checking'
  useEffect(() => {
    if (!checking) return
    call<Me>('/auth/me')
      .then((me) => setGate({ state: 'in', me }))
      .catch((err: { status?: number }) =>
        setGate(err.status === 401 ? { state: 'login' } : { state: 'open' }),
      )
  }, [checking])
  const logout = async () => {
    await call<void>('/auth/logout', 'POST').catch(() => undefined)
    setGate({ state: 'login' })
  }
  if (gate.state === 'checking') return null
  if (gate.state === 'login') return <LoginScreen onIn={(me) => setGate({ state: 'in', me })} />
  return <>{children(gate.state === 'in' ? gate.me : null, logout)}</>
}

function LoginScreen({ onIn }: { onIn(me: Me): void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      onIn(await call<Me>(`/auth/${mode}`, 'POST', { email, password }))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="easyschool-app r-auth">
      <form className="r-auth-card" onSubmit={submit}>
        <h1>EasySchool</h1>
        <p>
          {mode === 'login' ? 'Log in to see your week.' : 'Create an account with your email.'}
        </p>
        <label>
          Email
          <input
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            required
          />
        </label>
        {error && (
          <p className="r-auth-error" role="alert">
            {error}
          </p>
        )}
        <button className="r-button r-primary" disabled={busy}>
          {mode === 'login' ? 'Log in' : 'Create account'}
        </button>
        <button
          type="button"
          className="r-auth-switch"
          onClick={() => {
            setMode(mode === 'login' ? 'register' : 'login')
            setError('')
          }}
        >
          {mode === 'login' ? 'No account yet? Sign up' : 'Already have an account? Log in'}
        </button>
      </form>
    </div>
  )
}
