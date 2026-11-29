import { useState } from 'react'
import { dateLabel, publicCourseUrl, safeUrl, sourceNames } from '../lib/domain'
import { Icon } from '../components/Icon'
import { Empty, PageTitle } from '../components/common'
import type { Source } from '../api/types'

export function SourcesView({
  sources,
  demo,
  busy,
  canEdit,
  onAdd,
  onDelete,
  onSync,
}: {
  sources: Source[]
  demo: boolean
  busy: boolean
  /** Adding and removing sources is admin-only on the backend; students only sync. */
  canEdit: boolean
  onAdd(name: string, url: string): Promise<void>
  onDelete(id: string): Promise<void>
  onSync(ids: string[]): Promise<void>
}) {
  const [name, setName] = useState('')
  const [url, setUrl] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [error, setError] = useState('')
  const [removing, setRemoving] = useState<string | null>(null)
  return (
    <>
      <PageTitle eyebrow="FIVE PLACES. ONE CLEAR PICTURE." title="Your sources">
        Public course pages and clearly labelled simulated university portals. No real student
        accounts are connected.
      </PageTitle>
      <div className="r-source-notice">
        <Icon name="shield" size={19} />
        <div>
          <strong>
            {demo
              ? 'You’re exploring synthetic sample data.'
              : 'Your university credentials stay out of this demo.'}
          </strong>
          <p>
            {demo
              ? 'Adding or syncing a source changes this demo workspace only. No website is fetched in demo mode.'
              : 'The backend fetches public pages. Moodle, MAIS, mail and timetable data come from the team’s simulator.'}
          </p>
        </div>
      </div>
      <div className="r-section-heading">
        <h2>
          Connected sources <span className="r-count">{sources.length}</span>
        </h2>
        {canEdit && (
          <button
            className="r-button r-primary r-small"
            onClick={() => {
              setShowForm(!showForm)
              setError('')
            }}
          >
            <Icon name="plus" size={15} />
            Add course page
          </button>
        )}
      </div>
      {canEdit && showForm && (
        <form
          className="r-source-form"
          onSubmit={async (event) => {
            event.preventDefault()
            setError('')
            const publicUrl = publicCourseUrl(url)
            if (!publicUrl || !name.trim()) {
              setError(
                'Enter a name and a public course-page URL without account credentials. Local and private-network addresses are not supported.',
              )
              return
            }
            try {
              await onAdd(name.trim(), publicUrl)
              setName('')
              setUrl('')
              setShowForm(false)
            } catch (err) {
              setError(err instanceof Error ? err.message : 'Could not add source.')
            }
          }}
        >
          <div className="r-source-presets">
            <span>School profile pages:</span>
            {[
              ['KP', 'https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html'],
              ['UX', 'https://kurzy.kpi.fei.tuke.sk/ux/index.html'],
              ['DBS', 'https://kurzy.kpi.fei.tuke.sk/dbs/index.html'],
            ].map(([code, page]) => (
              <button
                key={code}
                type="button"
                className="r-button r-small"
                onClick={() => {
                  setName(code)
                  setUrl(page)
                }}
              >
                Use {code}
              </button>
            ))}
          </div>
          <label>
            Course or page name
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="e.g. Component Programming"
              maxLength={120}
              required
            />
          </label>
          <label>
            Public course-page URL
            <input
              type="url"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              placeholder="https://kurzy.kpi.fei.tuke.sk/..."
              maxLength={2000}
              required
            />
          </label>
          <button className="r-button r-primary" disabled={busy}>
            Add source
          </button>
        </form>
      )}
      {error && (
        <div className="r-error" role="alert">
          {error}
        </div>
      )}
      <div className="r-source-grid">
        {sources.map((source) => (
          <article className="r-source-card" key={source.id}>
            <div className="r-source-top">
              <span className={'r-source-icon r-source-' + source.type}>
                <Icon
                  name={
                    source.type === 'mail'
                      ? 'mail'
                      : source.type === 'course_page'
                        ? 'globe'
                        : source.type === 'timetable'
                          ? 'calendar'
                          : 'book'
                  }
                  size={24}
                />
              </span>
              <span className={'r-badge ' + (source.real ? 'r-blue' : '')}>
                {source.real ? (demo ? 'PUBLIC PAGE SAMPLE' : 'PUBLIC PAGE') : 'SIMULATION'}
              </span>
            </div>
            <h3>{source.name.replace(' (SIMULATION)', '')}</h3>
            <p>
              {sourceNames[source.type]}
              {source.real ? ' · no account required' : ' · synthetic student data'}
            </p>
            <div className={'r-source-state is-' + source.status}>
              <span />
              {source.status === 'ok'
                ? 'Ready to sync'
                : source.status === 'stale'
                  ? 'Needs a refresh'
                  : 'Sync needs attention'}
            </div>
            {source.error && <p className="r-source-error">{source.error}</p>}
            <div className="r-source-bottom">
              <span>
                {source.last_synced_at
                  ? `Last checked ${dateLabel(source.last_synced_at, { hour: '2-digit', minute: '2-digit' })}`
                  : 'Not synced yet'}
              </span>
              <button
                className="r-icon-button"
                aria-label={'Sync ' + source.name}
                disabled={busy}
                onClick={() =>
                  onSync([source.id]).catch((err) =>
                    setError(err instanceof Error ? err.message : 'Sync failed.'),
                  )
                }
              >
                <Icon name="sync" size={16} />
              </button>
            </div>
            {source.type === 'course_page' && (
              <div className="r-source-links">
                {safeUrl(source.url) && (
                  <a href={safeUrl(source.url)!} target="_blank" rel="noopener noreferrer">
                    View page <Icon name="external" size={12} />
                  </a>
                )}
                {canEdit && (
                  <button
                    className="r-text-button"
                    disabled={busy}
                    onClick={() => setRemoving(source.id)}
                  >
                    Remove source
                  </button>
                )}
              </div>
            )}
          </article>
        ))}
      </div>
      {!sources.length && (
        <Empty icon="link" title="Your sources start here">
          Add a public course page, or connect the configured simulator through the backend.
        </Empty>
      )}
      {removing && (
        <div className="r-inline-confirm" role="alert">
          <span>Remove this source? Existing task evidence stays in your history.</span>
          <button className="r-button r-small" onClick={() => setRemoving(null)}>
            Cancel
          </button>
          <button
            className="r-button r-small r-danger"
            disabled={busy}
            onClick={async () => {
              try {
                await onDelete(removing)
                setRemoving(null)
                setError('')
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Could not remove source.')
              }
            }}
          >
            Remove
          </button>
        </div>
      )}
    </>
  )
}
