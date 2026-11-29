import { WeekOverview } from './WeekOverview'
import type { ClockStatus, SyncResult, Task, Workspace } from '../api/types'
import type { Filter, View } from '../layout/navigation'
import {
  addDays,
  dateLabel,
  deadlineLabel,
  kindNames,
  focusWeek,
  localDate,
  weekStart,
} from '../lib/domain'
import { Icon } from '../components/Icon'
import { Empty } from '../components/common'

export interface BoardState {
  week: string
  setWeek(week: string): void
  filter: Filter
  setFilter(filter: Filter): void
  course: string
  setCourse(course: string): void
  query: string
  setQuery(query: string): void
  day: string | null
  setDay(day: string | null): void
  allDates: boolean
  setAllDates(all: boolean): void
}

interface Props {
  board: BoardState
  workspace: Workspace
  visibleTasks: Task[]
  weekActive: Task[]
  clockStatus: ClockStatus | null
  calendarNow: Date
  today: string
  demo: boolean
  errors: Record<string, string>
  syncResult: SyncResult | null
  openTask(id: string): void
  navigate(view: View): void
}

/** My week: the week at a glance, the calendar strip with filters and the task list. */
export function WeekPage({
  board,
  workspace,
  visibleTasks,
  weekActive,
  clockStatus,
  calendarNow,
  today,
  demo,
  errors,
  syncResult,
  openTask,
  navigate,
}: Props) {
  const { week, setWeek, filter, setFilter, course, setCourse, query, setQuery } = board
  const { day, setDay, allDates, setAllDates } = board
  return (
    <>
      <WeekOverview
        tasks={workspace.tasks}
        week={focusWeek()}
        currentWeek={weekStart()}
        clock={clockStatus}
        now={calendarNow}
        onOpen={openTask}
      />{' '}
      <div className="r-overview-layout">
        <section className="r-board" aria-labelledby="coming-up-title">
          <div className="r-section-heading">
            <div>
              <h2 id="coming-up-title">
                {filter === 'dismissed' ? 'Dismissed tasks' : allDates ? 'All tasks' : 'Day by day'}
                <span className="r-count">{visibleTasks.length}</span>
              </h2>
            </div>
            <div className="r-week-controls">
              <button
                className="r-icon-button"
                aria-label="Previous week"
                onClick={() => {
                  setAllDates(false)
                  setWeek(addDays(week, -7))
                  setDay(null)
                }}
              >
                <Icon name="chevron" className="r-rotate" size={17} />
              </button>
              <button
                className="r-text-button"
                onClick={() => {
                  setAllDates(false)
                  setWeek(focusWeek())
                  setDay(null)
                }}
              >
                Today
              </button>
              <button
                className="r-icon-button"
                aria-label="Next week"
                onClick={() => {
                  setAllDates(false)
                  setWeek(addDays(week, 7))
                  setDay(null)
                }}
              >
                <Icon name="chevron" size={17} />
              </button>
            </div>
          </div>
          <div className="r-week-strip" aria-label="Filter by day">
            {Array.from({ length: 7 }, (_, index) => {
              const value = addDays(week, index)
              const count = weekActive.filter(
                (task) => task.deadline && localDate(task.deadline) === value,
              ).length
              return (
                <button
                  key={value}
                  className={
                    (day === value ? 'is-selected ' : '') + (today === value ? 'is-today' : '')
                  }
                  aria-pressed={day === value}
                  aria-label={dateLabel(value, { weekday: 'long' }) + `, ${count} tasks`}
                  onClick={() => {
                    setAllDates(false)
                    setDay(day === value ? null : value)
                  }}
                >
                  <small>
                    {dateLabel(value, {
                      weekday: 'short',
                      day: undefined,
                      month: undefined,
                    })}
                  </small>
                  <strong>{Number(value.slice(-2))}</strong>
                  <span className={count ? 'has-tasks' : ''}>
                    {count > 0 ? '•'.repeat(Math.min(count, 3)) : '·'}
                  </span>
                </button>
              )
            })}
          </div>
          <div className="r-board-filters">
            <button
              className="r-button r-small"
              aria-pressed={allDates}
              onClick={() => {
                setAllDates(!allDates)
                setDay(null)
              }}
            >
              {allDates ? 'Show selected week' : 'All dates'}
            </button>
            <div className="r-segmented">
              {(['todo', 'review', 'confirmed', 'done'] as const).map((value) => (
                <button
                  key={value}
                  className={filter === value ? 'is-active' : ''}
                  onClick={() => setFilter(value)}
                >
                  {
                    {
                      todo: 'To do',
                      review: 'To review',
                      confirmed: 'Confirmed',
                      done: 'Done',
                    }[value]
                  }
                </button>
              ))}
            </div>
            <select
              aria-label="Filter tasks by course"
              value={course}
              onChange={(event) => setCourse(event.target.value)}
            >
              <option value="">All courses</option>
              {[...new Set(workspace.tasks.map((task) => task.course_code))].sort().map((code) => (
                <option key={code} value={code}>
                  {code}
                </option>
              ))}
            </select>
          </div>
          <label className="r-task-search">
            <Icon name="search" size={16} />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Find a task or course…"
              aria-label="Search tasks"
            />
          </label>
          <div className="r-task-list">
            {visibleTasks.map((task) => (
              <button
                className={
                  'r-task-card ' +
                  (task.status === 'done' ? 'is-done ' : '') +
                  (task.flags.includes('conflict') ? 'has-conflict' : '')
                }
                key={task.id}
                onClick={() => openTask(task.id)}
                aria-label={(task.status === 'proposed' ? 'Review ' : 'View ') + task.title}
              >
                <span
                  className={
                    'r-task-state ' +
                    (task.status === 'confirmed' || task.status === 'done' ? 'is-confirmed' : '')
                  }
                >
                  <Icon
                    name={
                      task.status === 'done' || task.status === 'confirmed'
                        ? 'check'
                        : task.flags.includes('conflict')
                          ? 'alert'
                          : 'clock'
                    }
                    size={17}
                  />
                </span>
                <span className="r-task-card-main">
                  <span className="r-task-topline">
                    <span className={'r-course-code r-course-' + task.course_code}>
                      {task.course_code}
                    </span>
                    <span>{kindNames[task.kind]}</span>
                    {task.flags.includes('changed') && (
                      <span className="r-task-tag r-blue">Deadline changed</span>
                    )}
                    {task.flags.includes('new') && <span className="r-task-tag r-mint">New</span>}
                  </span>
                  <strong className="r-task-title">{task.title}</strong>
                  <span className="r-task-bottomline">
                    <span>
                      <Icon name="clock" size={12} />
                      {deadlineLabel(task.deadline)}
                    </span>
                    <span>{task.submit_where || 'Location to verify'}</span>
                    {task.points_max !== null && <span>{task.points_max} pts</span>}
                  </span>
                  <span className="r-task-badges">
                    {task.status === 'dismissed' ? (
                      <span>Dismissed</span>
                    ) : task.flags.includes('conflict') ? (
                      <span className="r-task-issue">
                        <Icon name="alert" size={12} />
                        Sources disagree
                      </span>
                    ) : task.flags.includes('uncertain') && task.status !== 'confirmed' ? (
                      <span className="r-task-issue">
                        <Icon name="spark" size={12} />
                        Needs your verification
                      </span>
                    ) : task.status === 'confirmed' ? (
                      <span className="r-task-good">Confirmed by you</span>
                    ) : task.status === 'done' ? (
                      <span className="r-task-good">
                        Done ·{' '}
                        {task.submission_status === 'submitted' ? 'submitted' : 'marked complete'}
                      </span>
                    ) : (
                      <span>
                        {task.evidence.length} {task.evidence.length === 1 ? 'source' : 'sources'}{' '}
                        to check
                      </span>
                    )}
                  </span>
                </span>
                <Icon name="chevron" className="r-task-chevron" size={17} />
              </button>
            ))}
          </div>
          {!visibleTasks.length && (
            <Empty
              icon="check"
              title={filter === 'done' ? 'A clean slate, for now' : 'Nothing in this view'}
            >
              {course || day || query
                ? 'Try another day, course, or search.'
                : 'Sync your sources or choose another week.'}
            </Empty>
          )}
          <div className="r-board-footer">
            <span>
              <Icon name="shield" size={13} />
              Only you can confirm what goes on your plan.
            </span>
            <button
              className={'r-text-button ' + (filter === 'dismissed' ? 'is-active' : '')}
              onClick={() => setFilter(filter === 'dismissed' ? 'todo' : 'dismissed')}
            >
              {filter === 'dismissed' ? 'Back to tasks' : 'Dismissed tasks'}
            </button>
          </div>
        </section>
        <aside className="r-week-aside">
          <section className="r-aside-panel">
            <div className="r-section-heading">
              <h3>All your places</h3>
              <span>{workspace.sources.length}</span>
            </div>
            <div className="r-mini-sources">
              {workspace.sources.map((source) => (
                <button key={source.id} onClick={() => navigate('sources')}>
                  <span className={'r-mini-source-icon r-source-' + source.type}>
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
                      size={16}
                    />
                  </span>
                  <span>
                    <strong>{source.name.replace(' (SIMULATION)', '')}</strong>
                    <small>
                      {source.real
                        ? demo
                          ? 'Public page sample'
                          : 'Public course page'
                        : 'Simulation'}
                    </small>
                  </span>
                  <i className={'r-source-dot is-' + source.status} />
                </button>
              ))}
            </div>
            {errors.sources && <p className="r-panel-error">Sources could not be refreshed.</p>}
            <button className="r-text-button r-aside-link" onClick={() => navigate('sources')}>
              Manage sources <Icon name="arrow" size={14} />
            </button>
          </section>
        </aside>
      </div>
      {syncResult && (
        <div className="r-sync-receipt" role="status">
          <Icon name="check" size={16} />
          <span>
            Last {demo ? 'demo ' : ''}sync: {syncResult.new} new · {syncResult.changed} changed ·{' '}
            {syncResult.conflicts} {syncResult.conflicts === 1 ? 'conflict' : 'conflicts'} ·{' '}
            {(syncResult.duration_ms / 1000).toFixed(1)} seconds
            {demo ? ' (simulated)' : ''}
          </span>
          <button className="r-text-button" onClick={() => navigate('sources')}>
            Source details
          </button>
        </div>
      )}
    </>
  )
}
