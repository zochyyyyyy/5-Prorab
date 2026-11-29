import { useEffect, useState } from 'react'
import { call, type Me } from '../api/account'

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
