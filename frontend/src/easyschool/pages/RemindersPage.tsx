import { useState } from 'react'
import { kindNames } from '../lib/domain'
import { Icon } from '../components/Icon'
import { PageTitle } from '../components/common'
import type { Course, ReminderRule, ReminderSettings, TaskKind } from '../api/types'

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
