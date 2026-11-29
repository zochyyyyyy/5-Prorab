import { useState } from 'react'
import {
  deadlineLabel,
  dateLabel,
  courseThreshold,
  kindNames,
  publicCourseUrl,
  safeUrl,
  sourceNames,
} from './domain'
import { Icon, type IconName } from './Icon'
import type {
  Change,
  Course,
  Receipt,
  ReminderRule,
  ReminderSettings,
  Source,
  TaskKind,
} from './types'

export function Empty({
  icon = 'book',
  title,
  children,
}: {
  icon?: IconName
  title: string
  children?: React.ReactNode
}) {
  return (
    <div className="r-empty">
      <span className="r-empty-icon">
        <Icon name={icon} size={25} />
      </span>
      <h3>{title}</h3>
      {children && <p>{children}</p>}
    </div>
  )
}
export function PageTitle({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string
  title: string
  children: React.ReactNode
}) {
  return (
    <div className="r-page-title">
      <div className="r-eyebrow">{eyebrow}</div>
      <h1>
        {title}
        <span>.</span>
      </h1>
      <p>{children}</p>
    </div>
  )
}
export function ChangesView({
  changes,
  sources,
  busy,
  onOpen,
  onSeen,
}: {
  changes: Change[]
  sources: Source[]
  busy: boolean
  onOpen(id: string): void
  onSeen(ids: string[]): Promise<void>
}) {
  const [unseenOnly, setUnseenOnly] = useState(false)
  const [course, setCourse] = useState('')
  const courses = [...new Set(changes.map((change) => change.course_code).filter(Boolean))].sort()
  const visible = changes.filter(
    (change) => (!unseenOnly || !change.seen) && (!course || change.course_code === course),
  )
  const unseen = changes.filter((change) => !change.seen)
  const [error, setError] = useState('')
  return (
    <>
      <PageTitle eyebrow="NOTHING IMPORTANT GETS LOST" title="A little has changed">
        Deadline moved? A new assignment? Here’s what changed between syncs.
      </PageTitle>
      <div className="r-view-toolbar">
        <div className="r-segmented">
          <button className={!unseenOnly ? 'is-active' : ''} onClick={() => setUnseenOnly(false)}>
            All changes <span>{changes.length}</span>
          </button>
          <button className={unseenOnly ? 'is-active' : ''} onClick={() => setUnseenOnly(true)}>
            Unread <span>{unseen.length}</span>
          </button>
        </div>
        <select
          className="r-change-course"
          aria-label="Filter changes by course"
          value={course}
          onChange={(event) => setCourse(event.target.value)}
        >
          <option value="">All courses</option>
          {courses.map((code) => (
            <option key={code} value={code}>
              {code}
            </option>
          ))}
        </select>
        <button
          className="r-button r-small"
          disabled={busy || !unseen.length}
          onClick={async () => {
            try {
              await onSeen(unseen.map((change) => change.id))
              setError('')
            } catch (err) {
              setError(String(err instanceof Error ? err.message : err))
            }
          }}
        >
          <Icon name="check" size={15} />
          Mark all read
        </button>
      </div>
      {error && (
        <div className="r-error" role="alert">
          {error}
        </div>
      )}
      {!visible.length ? (
        <Empty icon="changes" title="You’re all caught up">
          New changes appear after you sync your sources.
        </Empty>
      ) : (
        <div className="r-change-list">
          {visible.map((change) => (
            <article
              className={'r-change-card ' + (!change.seen ? 'is-unread' : '')}
              key={change.id}
            >
              <div
                className={
                  'r-change-icon ' +
                  (change.kind === 'deadline_changed' || change.kind === 'conflict'
                    ? 'r-amber'
                    : 'r-blue')
                }
              >
                <Icon
                  name={
                    change.kind === 'deadline_changed'
                      ? 'clock'
                      : change.kind === 'conflict'
                        ? 'alert'
                        : 'plus'
                  }
                />
              </div>
              <div className="r-change-main">
                <div className="r-change-heading">
                  <span className={'r-course-code r-course-' + change.course_code}>
                    {change.course_code}
                  </span>
                  <strong>
                    {change.kind === 'deadline_changed'
                      ? 'A deadline moved'
                      : change.kind === 'created'
                        ? 'A new task appeared'
                        : change.kind === 'conflict'
                          ? 'Two sources disagree'
                          : change.kind === 'removed'
                            ? 'A task was removed at the source'
                            : 'A task was updated'}
                  </strong>
                  {!change.seen && <span className="r-unread-dot" aria-label="Unread" />}
                </div>
                <div className="r-change-values">
                  {change.old_value && (
                    <del>
                      {change.field === 'deadline'
                        ? deadlineLabel(change.old_value)
                        : change.old_value}
                    </del>
                  )}
                  {change.old_value && change.new_value && <Icon name="arrow" size={14} />}
                  {change.new_value && (
                    <strong>
                      {change.field === 'deadline'
                        ? deadlineLabel(change.new_value)
                        : change.new_value}
                    </strong>
                  )}
                </div>
                <small>
                  {sources.find((source) => source.id === change.source_id)?.name ??
                    'Source update'}{' '}
                  · {dateLabel(change.detected_at, { hour: '2-digit', minute: '2-digit' })}
                </small>
              </div>
              {change.kind !== 'removed' && (
                <button className="r-text-button" onClick={() => onOpen(change.task_id)}>
                  Review <Icon name="arrow" size={14} />
                </button>
              )}
            </article>
          ))}
        </div>
      )}
    </>
  )
}

export function SourcesView({
  sources,
  demo,
  busy,
  onAdd,
  onDelete,
  onSync,
}: {
  sources: Source[]
  demo: boolean
  busy: boolean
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
      </div>
      {showForm && (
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
                <button
                  className="r-text-button"
                  disabled={busy}
                  onClick={() => setRemoving(source.id)}
                >
                  Remove source
                </button>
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

export function CoursesView({
  courses,
  onCourse,
}: {
  courses: Course[]
  onCourse(code: string): void
}) {
  const names = {
    on_track: 'On track',
    at_risk: 'Needs attention',
    failed: 'Below requirement',
    passed: 'Passed',
    unknown: 'Not enough information',
  }
  return (
    <>
      <PageTitle eyebrow="KNOW WHERE YOU STAND" title="One semester, in perspective">
        Recorded points, open tasks, and the actual course requirements. One less spreadsheet to
        keep.
      </PageTitle>
      {!courses.length ? (
        <Empty title="No courses yet">
          Sync your sources to bring your courses into EasySchool.
        </Empty>
      ) : (
        <div className="r-course-grid">
          {courses.map((course) => {
            const threshold = courseThreshold(course)
            return (
              <article className="r-course-card" key={course.code}>
                <div className="r-course-card-top">
                  <span className={'r-course-code r-course-' + course.code}>{course.code}</span>
                  <span
                    className={
                      'r-badge ' +
                      (course.pass_status === 'at_risk' || course.pass_status === 'failed'
                        ? 'r-amber'
                        : course.pass_status === 'unknown'
                          ? ''
                          : 'r-green')
                    }
                  >
                    {names[course.pass_status]}
                  </span>
                </div>
                <h3>{course.name}</h3>
                <small>
                  {course.credits === null ? 'Credits unverified' : `${course.credits} credits`} ·{' '}
                  {course.open_tasks} open {course.open_tasks === 1 ? 'task' : 'tasks'}
                </small>
                <div className="r-points">
                  <strong>
                    {course.points_current ?? '—'}
                    <span> / {course.points_max ?? 'unknown'} points</span>
                  </strong>
                  <span>
                    {threshold.known ? `${course.points_needed} needed` : 'Threshold unverified'}
                  </span>
                </div>
                {course.points_max !== null &&
                  course.points_max > 0 &&
                  course.points_current !== null && (
                    <div
                      className="r-progress"
                      role="progressbar"
                      aria-label={course.name + ' recorded points'}
                      aria-valuemin={0}
                      aria-valuemax={course.points_max}
                      aria-valuenow={course.points_current}
                    >
                      <span
                        style={{
                          width: `${Math.max(0, Math.min(100, (course.points_current / course.points_max) * 100))}%`,
                        }}
                      />
                      {threshold.known && (
                        <i
                          style={{
                            left: `${Math.min(100, (course.points_needed! / course.points_max) * 100)}%`,
                          }}
                        />
                      )}
                    </div>
                  )}
                <p className="r-pass-rule">
                  {course.pass_rules_text ||
                    'No pass rule was found. Check the course information.'}
                </p>
                <div className="r-course-needed">
                  {!threshold.known ? (
                    <>
                      <Icon name="alert" size={15} />
                      Check the original rules before planning your points.
                    </>
                  ) : threshold.remaining! > 0 ? (
                    <>
                      <Icon name="spark" size={15} />
                      {threshold.remaining} more points to meet the recorded threshold
                    </>
                  ) : (
                    <>
                      <Icon name="check" size={15} />
                      Recorded points meet this threshold
                    </>
                  )}
                </div>
                {safeUrl(course.url) && (
                  <a
                    className="r-text-button"
                    href={safeUrl(course.url)!}
                    target="_blank"
                    rel="noreferrer noopener"
                  >
                    Read original course rules <Icon name="external" size={14} />
                  </a>
                )}
                {course.exam_terms.map((term) => (
                  <div className="r-exam-term" key={term.id}>
                    <div>
                      <strong>{deadlineLabel(term.date)}</strong>
                      <small>{term.room}</small>
                    </div>
                    <span
                      className={
                        'r-badge ' + (term.capacity - term.registered <= 3 ? 'r-amber' : '')
                      }
                    >
                      {term.is_registered
                        ? 'Registered'
                        : !term.registration_open
                          ? 'Registration closed'
                          : `${Math.max(0, term.capacity - term.registered)} / ${term.capacity} places left`}
                    </span>
                  </div>
                ))}
                <div className="r-course-footer">
                  <span>
                    {course.next_deadline
                      ? `Next: ${dateLabel(course.next_deadline)}`
                      : 'No upcoming deadline'}
                  </span>
                  <button className="r-text-button" onClick={() => onCourse(course.code)}>
                    View tasks <Icon name="arrow" size={14} />
                  </button>
                </div>
              </article>
            )
          })}
        </div>
      )}
      <p className="r-section-note r-course-footnote">
        Points are only part of the picture. Attendance, exams, and other requirements may still
        apply; read the course’s original rules.
      </p>
    </>
  )
}

const offsets = [336, 168, 72, 48, 24, 0]
const offsetLabel = (hours: number) =>
  hours === 0 ? 'On the day' : `${hours / 24} ${hours === 24 ? 'day' : 'days'} before`
export function RemindersView({
  settings,
  courses,
  busy,
  demo,
  onSave,
  onTest,
}: {
  settings: ReminderSettings
  courses: Course[]
  busy: boolean
  demo: boolean
  onSave(settings: ReminderSettings): Promise<void>
  onTest(): Promise<void>
}) {
  const [draft, setDraft] = useState(() => structuredClone(settings))
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [savedDraft, setSavedDraft] = useState('')
  const updateRule = (index: number, patch: Partial<ReminderRule>) => {
    setDraft((current) => ({
      ...current,
      rules: current.rules.map((rule, i) => (i === index ? { ...rule, ...patch } : rule)),
    }))
    setSaved(false)
  }
  const toggle = (values: number[], value: number) =>
    values.includes(value)
      ? values.filter((v) => v !== value)
      : [...values, value].sort((a, b) => b - a)
  return (
    <>
      <PageTitle eyebrow="A NUDGE, AT THE RIGHT TIME" title="Make room to remember less">
        Choose what reaches you and when. Quiet hours keep late-night updates from interrupting your
        rest.
      </PageTitle>
      <form
        className="r-settings"
        onSubmit={async (event) => {
          event.preventDefault()
          setError('')
          setSaved(false)
          const keys = draft.course_overrides.map(
            (override) => override.course_code + '/' + override.kind,
          )
          if (new Set(keys).size !== keys.length) {
            setError('Use one reminder override per course and task type.')
            return
          }
          try {
            await onSave(draft)
            setSavedDraft(JSON.stringify(draft))
            setSaved(true)
          } catch (err) {
            setError(err instanceof Error ? err.message : 'Could not save settings.')
          }
        }}
      >
        <section className="r-settings-card">
          <h2>
            <Icon name="bell" />
            Before a deadline
          </h2>
          <p>Use different lead times for different kinds of work.</p>
          {draft.rules.map((rule, index) => (
            <fieldset className="r-rule" key={rule.kind}>
              <legend>{kindNames[rule.kind]}</legend>
              <div className="r-offsets">
                {[...new Set([...offsets, ...rule.offsets_hours])]
                  .sort((a, b) => b - a)
                  .map((value) => (
                    <label key={value}>
                      <input
                        type="checkbox"
                        checked={rule.offsets_hours.includes(value)}
                        onChange={() =>
                          updateRule(index, { offsets_hours: toggle(rule.offsets_hours, value) })
                        }
                      />
                      <span>{offsetLabel(value)}</span>
                    </label>
                  ))}
              </div>
              <div className="r-rule-time">
                <label>
                  Send at
                  <input
                    type="time"
                    value={rule.at_time}
                    onChange={(event) => updateRule(index, { at_time: event.target.value })}
                    required
                  />
                </label>
                {rule.day_of_at_time !== undefined && (
                  <label>
                    On the deadline day
                    <input
                      type="time"
                      value={rule.day_of_at_time}
                      onChange={(event) =>
                        updateRule(index, { day_of_at_time: event.target.value })
                      }
                      required
                    />
                  </label>
                )}
              </div>
            </fieldset>
          ))}
        </section>
        <section className="r-settings-card">
          <div className="r-section-heading">
            <h2>
              <Icon name="book" />
              Course exceptions
            </h2>
            <button
              type="button"
              className="r-text-button"
              disabled={!courses.length}
              onClick={() =>
                setDraft((current) => ({
                  ...current,
                  course_overrides: [
                    ...current.course_overrides,
                    { course_code: courses[0].code, kind: 'assignment', offsets_hours: [72, 24] },
                  ],
                }))
              }
            >
              <Icon name="plus" size={14} />
              Add exception
            </button>
          </div>
          <p>Override the lead times for a specific course and task type.</p>
          {!draft.course_overrides.length && (
            <small className="r-muted">Your defaults apply to every course.</small>
          )}
          {draft.course_overrides.map((override, index) => (
            <div className="r-override" key={index}>
              <div className="r-override-fields">
                <label>
                  Course
                  <select
                    value={override.course_code}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        course_overrides: current.course_overrides.map((item, i) =>
                          i === index ? { ...item, course_code: event.target.value } : item,
                        ),
                      }))
                    }
                  >
                    {courses.map((course) => (
                      <option key={course.code} value={course.code}>
                        {course.code}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Task type
                  <select
                    value={override.kind}
                    onChange={(event) =>
                      setDraft((current) => ({
                        ...current,
                        course_overrides: current.course_overrides.map((item, i) =>
                          i === index ? { ...item, kind: event.target.value as TaskKind } : item,
                        ),
                      }))
                    }
                  >
                    {Object.entries(kindNames).map(([kind, label]) => (
                      <option key={kind} value={kind}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="r-icon-button"
                  aria-label={`Remove ${override.course_code} reminder exception`}
                  onClick={() =>
                    setDraft((current) => ({
                      ...current,
                      course_overrides: current.course_overrides.filter((_, i) => i !== index),
                    }))
                  }
                >
                  <Icon name="trash" size={16} />
                </button>
              </div>
              <div className="r-offsets">
                {[...new Set([...offsets, ...override.offsets_hours])]
                  .sort((a, b) => b - a)
                  .map((value) => (
                    <label key={value}>
                      <input
                        type="checkbox"
                        checked={override.offsets_hours.includes(value)}
                        onChange={() =>
                          setDraft((current) => ({
                            ...current,
                            course_overrides: current.course_overrides.map((item, i) =>
                              i === index
                                ? { ...item, offsets_hours: toggle(item.offsets_hours, value) }
                                : item,
                            ),
                          }))
                        }
                      />
                      <span>{offsetLabel(value)}</span>
                    </label>
                  ))}
              </div>
            </div>
          ))}
        </section>
        <section className="r-settings-card">
          <h2>
            <Icon name="spark" />
            When something changes
          </h2>
          <p>Let important changes reach you immediately.</p>
          <div className="r-check-grid">
            {['deadline_changed', 'created', 'conflict', 'exam_registration'].map((kind) => (
              <label key={kind}>
                <input
                  type="checkbox"
                  checked={draft.instant.includes(kind)}
                  onChange={() =>
                    setDraft((current) => ({
                      ...current,
                      instant: current.instant.includes(kind)
                        ? current.instant.filter((value) => value !== kind)
                        : [...current.instant, kind],
                    }))
                  }
                />
                {
                  {
                    deadline_changed: 'A deadline moves',
                    created: 'A new task appears',
                    conflict: 'Sources disagree',
                    exam_registration: 'Exam registration opens',
                  }[kind]
                }
              </label>
            ))}
          </div>
        </section>
        <section className="r-settings-card">
          <h2>
            <Icon name="clock" />
            Your rhythm
          </h2>
          <label className="r-toggle-line">
            <span>
              <strong>Weekly digest</strong>
              <small>A quiet overview of what’s ahead.</small>
            </span>
            <input
              type="checkbox"
              checked={draft.weekly_digest.enabled}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  weekly_digest: { ...current.weekly_digest, enabled: event.target.checked },
                }))
              }
            />
          </label>
          <div className="r-rule-time">
            <label>
              Day
              <select
                value={draft.weekly_digest.weekday}
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    weekly_digest: {
                      ...current.weekly_digest,
                      weekday: Number(event.target.value),
                    },
                  }))
                }
              >
                {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].map(
                  (day, index) => (
                    <option key={day} value={index}>
                      {day}
                    </option>
                  ),
                )}
              </select>
            </label>
            <label>
              Time
              <input
                type="time"
                value={draft.weekly_digest.time}
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    weekly_digest: { ...current.weekly_digest, time: event.target.value },
                  }))
                }
                required
              />
            </label>
          </div>
          <h3>Quiet hours</h3>
          <div className="r-rule-time">
            <label>
              From
              <input
                type="time"
                value={draft.quiet_hours.from}
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    quiet_hours: { ...current.quiet_hours, from: event.target.value },
                  }))
                }
                required
              />
            </label>
            <label>
              Until
              <input
                type="time"
                value={draft.quiet_hours.to}
                onChange={(event) =>
                  setDraft((current) => ({
                    ...current,
                    quiet_hours: { ...current.quiet_hours, to: event.target.value },
                  }))
                }
                required
              />
            </label>
          </div>
          <small className="r-muted">
            All times are Europe/Bratislava. Quiet hours may run overnight.
          </small>
        </section>
        <section className="r-settings-card">
          <h2>
            <Icon name="wifi" />
            Where reminders arrive
          </h2>
          <label className="r-toggle-line">
            <span>
              <strong>Discord</strong>
              <small>Use the team-configured notification channel.</small>
            </span>
            <input
              type="checkbox"
              checked={draft.channels.discord}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  channels: { ...current.channels, discord: event.target.checked },
                }))
              }
            />
          </label>
          <div className="r-toggle-line">
            <span>
              <strong>Web push</strong>
              <small>Not connected in this version.</small>
            </span>
            <span className="r-badge">Not available</span>
          </div>
          <button
            type="button"
            className="r-button r-small"
            disabled={busy || !draft.channels.discord}
            onClick={async () => {
              setError('')
              try {
                await onTest()
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Notification failed.')
              }
            }}
          >
            {demo ? 'Simulate a test notification' : 'Send a Discord test'}
          </button>
        </section>
        <div className="r-settings-save">
          {error && (
            <p className="r-error" role="alert">
              {error}
            </p>
          )}
          {saved && savedDraft === JSON.stringify(draft) && (
            <span className="r-saved" role="status">
              <Icon name="check" size={16} />
              {demo ? 'Saved in your demo workspace' : 'Reminder settings saved'}
            </span>
          )}
          <button className="r-button r-primary" disabled={busy}>
            Save reminder settings
          </button>
        </div>
      </form>
    </>
  )
}

export function ReceiptView({ receipt, demo }: { receipt: Receipt; demo: boolean }) {
  return (
    <>
      <PageTitle eyebrow="THE HASSLE RECEIPT" title="Less admin. More actual life">
        A transparent look at the effort EasySchool can remove. Every number tells you how it was
        obtained.
      </PageTitle>
      <div className="r-receipt-hero">
        <div className="r-easyschool-art" aria-hidden="true">
          <i />
          <i />
          <i />
          <span />
        </div>
        <div>
          <span className="r-eyebrow">ONE PERSON · ONE SYNC · ONE CLEAR PLAN</span>
          <h2>
            Close the tabs.
            <br />
            Keep the overview.
          </h2>
          <p>
            {demo
              ? 'These numbers are a synthetic example, not a measured result. The team will replace them with timed demo evidence.'
              : 'Measured, estimated and simulated values are labelled separately. A sync does not replace your review of uncertain information.'}
          </p>
        </div>
      </div>
      <div className="r-receipt-grid">
        {receipt.items.map((item, index) => (
          <article className="r-receipt-item" key={item.label + index}>
            <span
              className={
                'r-badge ' +
                (item.kind === 'measured' ? 'r-green' : item.kind === 'estimated' ? 'r-amber' : '')
              }
            >
              {item.kind}
            </span>
            <strong>
              {item.value.toLocaleString()}
              <span>{item.unit}</span>
            </strong>
            <p>{item.label}</p>
          </article>
        ))}
      </div>
      {!receipt.items.length && (
        <Empty icon="receipt" title="The receipt is not ready yet">
          Measured results will appear when the backend provides them.
        </Empty>
      )}
    </>
  )
}
