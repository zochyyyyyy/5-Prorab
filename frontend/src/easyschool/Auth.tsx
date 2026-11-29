import { useEffect, useState, type FormEvent, type ReactNode } from 'react'

export interface Me {
  id: number
  email: string
  is_admin: boolean
  courses: string[]
  portals_connected: boolean
}
interface SubscriptionCourse {
  code: string
  name: string
  has_source: boolean
  subscribed: boolean
}
type Gate = { state: 'checking' } | { state: 'open' } | { state: 'login' } | { state: 'in'; me: Me }

const base = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '')

async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(base + path, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let message = `Request failed (${response.status}).`
    try {
      message = ((await response.json()) as { error?: string }).error || message
    } catch {
      /* keep the status message */
    }
    throw Object.assign(new Error(message), { status: response.status })
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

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

/** Which courses the student follows; tasks and changes show only these. */
export function SubscriptionsPanel({ onSaved }: { onSaved(): void }) {
  const [courses, setCourses] = useState<SubscriptionCourse[] | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    call<{ courses: SubscriptionCourse[] }>('/subscriptions')
      .then((r) => setCourses(r.courses))
      .catch((err: Error) => setError(err.message))
  }, [])
  if (!courses) return error ? <p className="r-auth-error">{error}</p> : null
  const toggle = async (code: string) => {
    const chosen = courses
      .filter((c) => (c.code === code ? !c.subscribed : c.subscribed))
      .map((c) => c.code)
    setSaving(true)
    setError('')
    try {
      const r = await call<{ courses: SubscriptionCourse[] }>('/subscriptions', 'PUT', {
        courses: chosen,
      })
      setCourses(r.courses)
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }
  return (
    <section className="r-subscriptions" aria-label="My courses">
      <h2>My courses</h2>
      <p>Pick the courses you take. Your week, changes and reminders show only these.</p>
      <ul>
        {courses.map((c) => (
          <li key={c.code}>
            <label>
              <input
                type="checkbox"
                checked={c.subscribed}
                disabled={saving}
                onChange={() => toggle(c.code)}
              />
              <strong>{c.code}</strong> {c.name}
              {!c.has_source && <em> · no source yet</em>}
            </label>
          </li>
        ))}
      </ul>
      {error && <p className="r-auth-error">{error}</p>}
    </section>
  )
}

/** One switch for Moodle, MAIS and school mail (SIMULATION: the demo student's accounts). */
export function PortalsPanel({ onChanged }: { onChanged(): void }) {
  const [connected, setConnected] = useState<boolean | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    call<Me>('/auth/me')
      .then((me) => setConnected(me.portals_connected))
      .catch((err: Error) => setError(err.message))
  }, [])
  if (connected === null) return error ? <p className="r-auth-error">{error}</p> : null
  const toggle = async () => {
    setSaving(true)
    setError('')
    try {
      const me = await call<Me>('/portals', connected ? 'DELETE' : 'PUT')
      setConnected(me.portals_connected)
      onChanged()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }
  return (
    <section className="r-subscriptions r-portals" aria-label="School portals">
      <h2>School portals {connected ? '· connected' : ''}</h2>
      <p>
        {connected
          ? 'Moodle, MAIS and school mail are connected: assignments, teacher mails, your submissions, points, pass rules and exam terms are included.'
          : 'Only public course pages are used now. Connect Moodle, MAIS and school mail to add assignments, teacher mails, your submissions, points and exam terms.'}
      </p>
      <p className="r-portals-note">
        SIMULATION: this connects the demo student’s accounts in the portal simulator. No real
        university login.
      </p>
      <button
        className={'r-button ' + (connected ? '' : 'r-primary')}
        disabled={saving}
        onClick={toggle}
      >
        {connected ? 'Disconnect portals' : 'Connect Moodle, MAIS & mail'}
      </button>
      {error && <p className="r-auth-error">{error}</p>}
    </section>
  )
}

/** Connect a Discord channel: changes in the user's courses land there after every sync. */
export function DiscordPanel() {
  const [connected, setConnected] = useState<boolean | null>(null)
  const [url, setUrl] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    call<{ connected: boolean }>('/notify/discord')
      .then((r) => setConnected(r.connected))
      .catch((err: Error) => setError(err.message))
  }, [])
  const run = async (action: () => Promise<void>) => {
    setSaving(true)
    setError('')
    setNote('')
    try {
      await action()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }
  if (connected === null) return error ? <p className="r-auth-error">{error}</p> : null
  return (
    <section className="r-subscriptions r-portals" aria-label="Discord">
      <h2>Discord {connected ? '· connected' : ''}</h2>
      <p>
        {connected
          ? 'After every sync you get one message with what is new or moved in your courses.'
          : 'Get new and moved deadlines in a Discord channel. In Discord: Channel settings → Integrations → Webhooks → New webhook → Copy webhook URL.'}
      </p>
      {!connected && (
        <form
          className="r-discord-form"
          onSubmit={(e) => {
            e.preventDefault()
            run(async () => {
              const r = await call<{ connected: boolean }>('/notify/discord', 'PUT', {
                webhook_url: url,
              })
              setConnected(r.connected)
              setUrl('')
              setNote('Connected – check the channel for the first message.')
            })
          }}
        >
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://discord.com/api/webhooks/…"
            aria-label="Discord webhook URL"
            required
          />
          <button className="r-button r-primary" disabled={saving}>
            Connect Discord
          </button>
        </form>
      )}
      {connected && (
        <div className="r-button-row">
          <button
            className="r-button"
            disabled={saving}
            onClick={() =>
              run(async () => {
                await call('/notify/test', 'POST', { channel: 'discord' })
                setNote('Test message sent.')
              })
            }
          >
            Send a test message
          </button>
          <button
            className="r-button"
            disabled={saving}
            onClick={() =>
              run(async () => {
                setConnected(
                  (await call<{ connected: boolean }>('/notify/discord', 'DELETE')).connected,
                )
              })
            }
          >
            Disconnect
          </button>
        </div>
      )}
      {note && <p>{note}</p>}
      {error && <p className="r-auth-error">{error}</p>}
    </section>
  )
}
