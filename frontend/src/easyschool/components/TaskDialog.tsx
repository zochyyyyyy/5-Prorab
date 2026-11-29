import { useEffect, useRef, useState } from 'react'
import {
  deadlineLabel,
  fromLocalInput,
  kindNames,
  safeUrl,
  sourceNames,
  toLocalInput,
} from '../lib/domain'
import { Icon } from './Icon'
import type { Source, Task, TaskPatch } from '../api/types'

export function TaskDialog({
  task,
  sources,
  busy,
  onClose,
  onPatch,
  onResolve,
}: {
  task: Task
  sources: Source[]
  busy: boolean
  onClose(): void
  onPatch(patch: TaskPatch): Promise<void>
  onResolve(sourceId: string): Promise<void>
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(task.title)
  const [deadline, setDeadline] = useState(toLocalInput(task.deadline))
  const [where, setWhere] = useState(task.submit_where)
  const [checked, setChecked] = useState(false)
  const [error, setError] = useState('')
  const uncertain =
    task.confidence < 0.6 ||
    task.flags.includes('uncertain') ||
    !task.evidence.length ||
    task.evidence.some((e) => !e.quote_verified)
  const conflict = Boolean(task.conflict) || task.flags.includes('conflict')
  const sourceName = (id: string) => sources.find((source) => source.id === id)?.name ?? id
  useEffect(() => {
    const node = dialog.current!
    node.showModal()
    return () => node.close()
  }, [])
  const act = async (fn: () => Promise<void>) => {
    setError('')
    try {
      await fn()
      setChecked(false)
      return true
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save this change.')
      return false
    }
  }
  const save = async (event: React.SubmitEvent<HTMLFormElement>) => {
    event.preventDefault()
    try {
      const form = new FormData(event.currentTarget)
      const currentTitle = String(form.get('title') ?? '').trim()
      if (!currentTitle) throw new Error('Give the task a title.')
      const patch = {
        title: currentTitle,
        deadline: fromLocalInput(String(form.get('deadline') ?? '')),
        submit_where: String(form.get('submit_where') ?? '').trim(),
      }
      if (await act(() => onPatch(patch))) setEditing(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Check the date and time.')
    }
  }
  return (
    <dialog
      ref={dialog}
      className="r-task-dialog"
      aria-labelledby="task-dialog-title"
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className="r-dialog-content">
        <div className="r-dialog-top">
          <span>YOUR TASK, WITH THE CONTEXT</span>
          <button className="r-icon-button" aria-label="Close task details" onClick={onClose}>
            <Icon name="close" />
          </button>
        </div>
        <div className="r-dialog-heading">
          <span className={'r-course-code r-course-' + task.course_code}>{task.course_code}</span>
          <span className="r-muted">{task.course_name}</span>
          <span className="r-pill">{kindNames[task.kind]}</span>
        </div>
        <h2 id="task-dialog-title">{task.title}</h2>
        <div className="r-task-detail-status">
          <span
            className={
              'r-badge ' +
              (task.status === 'confirmed' || task.status === 'done' ? 'r-green' : 'r-blue')
            }
          >
            {task.status === 'proposed' ? 'Needs your review' : task.status}
          </span>
          <span className={'r-badge ' + (task.confidence < 0.6 ? 'r-amber' : '')}>
            {Math.round(Math.max(0, Math.min(1, task.confidence)) * 100)}% extraction confidence
          </span>
        </div>
        {task.description && <p className="r-dialog-description">{task.description}</p>}
        {error && (
          <div role="alert" className="r-error">
            <Icon name="alert" size={16} />
            {error}
          </div>
        )}
        {editing ? (
          <form className="r-edit-form" onSubmit={save}>
            <label>
              Task title
              <input
                name="title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                maxLength={300}
                required
              />
            </label>
            <label>
              Deadline · Bratislava time
              <input
                name="deadline"
                type="datetime-local"
                value={deadline}
                onChange={(event) => setDeadline(event.target.value)}
              />
              <button
                type="button"
                className="r-text-button"
                disabled={busy || !deadline}
                onClick={() => {
                  setDeadline('')
                  setChecked(false)
                }}
              >
                Clear deadline
              </button>
              <small>Leave empty if the deadline is still unknown.</small>
            </label>
            <label>
              Where to submit
              <input
                name="submit_where"
                value={where}
                onChange={(event) => setWhere(event.target.value)}
                maxLength={300}
              />
            </label>
            <div className="r-button-row">
              <button className="r-button r-primary" disabled={busy}>
                Save details
              </button>
              <button
                type="button"
                className="r-button"
                onClick={() => {
                  setEditing(false)
                  setError('')
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <>
            <div className="r-detail-grid">
              <div>
                <small>DEADLINE</small>
                <strong>{deadlineLabel(task.deadline)}</strong>
                <span>
                  {task.deadline_resolved_by === 'timetable'
                    ? 'Inferred from your timetable · verify'
                    : task.deadline_resolved_by === 'user'
                      ? 'Reviewed by you'
                      : task.deadline_raw || 'Check the source below'}
                </span>
              </div>
              <div>
                <small>DELIVERABLE</small>
                <strong>{task.deliverable || 'Not specified'}</strong>
                <span>{task.submit_where || 'Submission location unknown'}</span>
              </div>
              <div>
                <small>POINTS</small>
                <strong>
                  {task.points_max === null ? 'Not specified' : `${task.points_max} available`}
                </strong>
                <span>{task.submission_status.replaceAll('_', ' ')}</span>
              </div>
            </div>
            <button
              className="r-text-button"
              onClick={() => {
                setTitle(task.title)
                setDeadline(toLocalInput(task.deadline))
                setWhere(task.submit_where)
                setEditing(true)
              }}
            >
              <Icon name="edit" size={14} />
              Edit task details
            </button>
          </>
        )}
        {conflict && (
          <section className="r-conflict-panel" aria-labelledby="conflict-title">
            <h3 id="conflict-title">
              <Icon name="alert" size={17} />
              These sources disagree
            </h3>
            <p>
              Choose the deadline supported by the source you trust. The task stays in review until
              you confirm it.
            </p>
            {task.conflict?.values.map((value, index) => (
              <div className="r-conflict-option" key={value.source_id + index}>
                <div>
                  <strong>{deadlineLabel(value.value)}</strong>
                  <span>{sourceName(value.source_id)}</span>
                </div>
                <button
                  className="r-button r-small"
                  disabled={busy || editing}
                  onClick={() => act(() => onResolve(value.source_id))}
                >
                  Use this deadline
                </button>
              </div>
            ))}
            {!task.conflict?.values.length && (
              <p>Edit the deadline after checking the evidence below.</p>
            )}
          </section>
        )}
        <section className="r-evidence-section">
          <div className="r-section-heading">
            <h3>Why is this on your list?</h3>
            <span>
              {task.evidence.length} {task.evidence.length === 1 ? 'source' : 'sources'}
            </span>
          </div>
          <p className="r-section-note">
            Read the original wording before you confirm. A verified quote is a text match, not a
            guarantee that the interpretation is correct.
          </p>
          {task.evidence.map((evidence, index) => (
            <article className="r-evidence" key={evidence.source_id + index}>
              <div className="r-evidence-top">
                <span>
                  <Icon name={evidence.source_type === 'mail' ? 'mail' : 'book'} size={15} />
                  {evidence.title || sourceNames[evidence.source_type]}
                </span>
                <span
                  className={
                    'r-quote-status ' + (evidence.quote_verified ? 'is-verified' : 'is-unverified')
                  }
                >
                  <Icon name={evidence.quote_verified ? 'check' : 'alert'} size={12} />
                  {evidence.quote_verified ? 'Quote matched' : 'Verify quote'}
                </span>
              </div>
              <blockquote>{evidence.quote}</blockquote>
              <div className="r-evidence-footer">
                <span>{sourceNames[evidence.source_type]}</span>
                {safeUrl(evidence.url) && (
                  <a href={safeUrl(evidence.url)!} target="_blank" rel="noreferrer noopener">
                    Open source <Icon name="external" size={12} />
                  </a>
                )}
              </div>
            </article>
          ))}
          {!task.evidence.length && (
            <div className="r-empty-small">
              No supporting quotes are available. Check the source manually before confirming.
            </div>
          )}
        </section>
        {task.reminders.length > 0 && (
          <section className="r-reminder-preview">
            <Icon name="bell" size={16} />
            <div>
              <strong>Scheduled reminders</strong>
              {task.reminders.map((value) => (
                <span key={value}>{deadlineLabel(value)}</span>
              ))}
            </div>
          </section>
        )}
        <div className="r-dialog-actions">
          {task.status === 'proposed' && (
            <>
              {uncertain && (
                <label className="r-review-check">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(event) => setChecked(event.target.checked)}
                  />
                  I checked the sources and the deadline.
                </label>
              )}
              <div className="r-button-row">
                <button
                  className="r-button r-primary"
                  disabled={
                    busy || editing || conflict || !task.deadline || (uncertain && !checked)
                  }
                  onClick={() => act(() => onPatch({ status: 'confirmed' }))}
                >
                  <Icon name="check" size={16} />
                  Confirm task
                </button>
                <button
                  className="r-button"
                  disabled={busy || editing}
                  onClick={() => act(() => onPatch({ status: 'dismissed' }))}
                >
                  Dismiss
                </button>
              </div>
              {(conflict || !task.deadline) && (
                <small className="r-muted">
                  {conflict
                    ? 'Resolve the conflict before confirming.'
                    : 'Set a deadline before confirming.'}
                </small>
              )}
            </>
          )}
          {task.status === 'confirmed' && (
            <button
              className="r-button r-primary"
              disabled={busy || editing}
              onClick={() => act(() => onPatch({ status: 'done' }))}
            >
              <Icon name="check" size={16} />
              Mark as done
            </button>
          )}
          {(task.status === 'dismissed' || task.status === 'done') && (
            <button
              className="r-button"
              disabled={busy || editing}
              onClick={() => act(() => onPatch({ status: 'proposed' }))}
            >
              Restore to review
            </button>
          )}
        </div>
      </div>
    </dialog>
  )
}
