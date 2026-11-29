import { useEffect, useState } from 'react'
import { call } from '../api/account'
import { show } from '../lib/notifications'

/** Connect a Discord channel: changes in the user's courses land there after every sync. */
export function DiscordPanel() {
  const [connected, setConnected] = useState<boolean | null>(null)
  const [url, setUrl] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [preview, setPreview] = useState('')
  useEffect(() => {
    call<{ connected: boolean }>('/notify/discord')
      .then((r) => setConnected(r.connected))
      .catch((err: Error) => setError(err.message))
  }, [])
  const run = async (action: () => Promise<void>) => {
    setSaving(true)
    setError('')
    setNote('')
    setPreview('')
    try {
      await action()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }
  const example = () =>
    run(async () => {
      const r = await call<{ sent: boolean; text: string }>('/notify/example', 'POST')
      setPreview(r.text)
      setNote(r.sent ? 'Example reminder sent to your Discord channel.' : 'Preview (not sent):')
      const [title, ...rest] = r.text.replace(/\*\*/g, '').split('\n')
      show(title, rest.join('\n'))
    })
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
        <button className="r-button r-small" disabled={saving} onClick={example}>
          Preview a reminder
        </button>
      )}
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
          <button className="r-button r-primary" disabled={saving} onClick={example}>
            Send an example reminder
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
      {preview && <pre className="r-discord-preview">{preview.replace(/\*\*/g, '')}</pre>}
      {error && <p className="r-auth-error">{error}</p>}
    </section>
  )
}
