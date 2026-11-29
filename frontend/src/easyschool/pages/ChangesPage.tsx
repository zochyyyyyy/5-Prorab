import { useState } from 'react'
import { deadlineLabel, dateLabel } from '../lib/domain'
import { Icon } from '../components/Icon'
import { Empty, PageTitle } from '../components/common'
import type { Change, Source, Task } from '../api/types'

export function ChangesView({
  changes,
  tasks,
  sources,
  busy,
  onOpen,
  onSeen,
}: {
  changes: Change[]
  tasks: Task[]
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
  const taskTitle = (change: Change) =>
    tasks.find((task) => task.id === change.task_id)?.title ?? ''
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
        {unseen.length > 0 && (
          <button
            className="r-button r-small"
            disabled={busy}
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
        )}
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
                        ? 'A new task appeared' +
                          (taskTitle(change) ? ': ' + taskTitle(change) : '')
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
