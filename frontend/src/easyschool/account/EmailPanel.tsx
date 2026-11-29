import { useEffect, useState } from 'react'
import { call } from '../api/account'

interface EmailStatus {
  connected: boolean
  address: string
  available: boolean
}

/** E-mail notifications to the address the account signed up with. */
export function EmailPanel() {
  const [status, setStatus] = useState<EmailStatus | null>(null)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    call<EmailStatus>('/notify/email')
      .then(setStatus)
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
  if (!status) return error ? <p className="r-auth-error">{error}</p> : null
  return (
    <section className="r-subscriptions r-portals" aria-label="E-mail">
      <h2>E-mail {status.connected ? '· on' : ''}</h2>
      <p>
        {status.connected
          ? `After every sync, what is new or moved in your courses goes to ${status.address}.`
          : status.available
            ? `Get new and moved deadlines by e-mail at ${status.address}.`
            : status.address.includes('@')
              ? 'E-mail is not set up on this server yet (SMTP settings in .env).'
              : 'This account has no e-mail address.'}
      </p>
      <div className="r-button-row">
        {!status.connected && (
          <button
            className="r-button r-primary"
            disabled={saving || !status.available}
            onClick={() =>
              run(async () => {
                setStatus(await call<EmailStatus>('/notify/email', 'PUT'))
                setNote('E-mail is on – check your inbox for the first message.')
              })
            }
          >
            Email me
          </button>
        )}
        {status.connected && (
          <>
            <button
              className="r-button r-primary"
              disabled={saving}
              onClick={() =>
                run(async () => {
                  const r = await call<{ channels: string[] }>('/notify/example', 'POST')
                  setNote(`Example reminder sent (${r.channels.join(', ') || 'nowhere'}).`)
                })
              }
            >
              Send an example reminder
            </button>
            <button
              className="r-button"
              disabled={saving}
              onClick={() =>
                run(async () => setStatus(await call<EmailStatus>('/notify/email', 'DELETE')))
              }
            >
              Turn off
            </button>
          </>
        )}
      </div>
      {note && <p>{note}</p>}
      {error && <p className="r-auth-error">{error}</p>}
    </section>
  )
}
