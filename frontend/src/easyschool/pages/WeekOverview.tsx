import {
  addDays,
  dateLabel,
  deadlineLabel,
  localDate,
  needsReview,
  weekLabel,
  weekPlan,
} from '../lib/domain'
import { Icon, type IconName } from '../components/Icon'
import type { ClockStatus, Task } from '../api/types'

interface Props {
  tasks: Task[]
  week: string
  currentWeek: string
  clock: ClockStatus | null
  now: Date
  onOpen: (id: string) => void
}

type Tone = 'late' | 'urgent' | 'soon' | 'calm'

/** "today", "tomorrow", "in 4 days" or "overdue", with a colour tone for the chip. */
function timeLeft(deadline: string, now: Date): { text: string; tone: Tone } {
  if (Date.parse(deadline) < now.getTime()) return { text: 'overdue', tone: 'late' }
  const days = Math.round(
    (Date.parse(`${localDate(deadline)}T12:00:00Z`) - Date.parse(`${localDate(now)}T12:00:00Z`)) /
      86400000,
  )
  if (days <= 0) return { text: 'today', tone: 'urgent' }
  if (days === 1) return { text: 'tomorrow', tone: 'urgent' }
  return { text: `in ${days} days`, tone: days <= 3 ? 'soon' : 'calm' }
}

/**
 * Today's teaching week (from the backend clock) plus the week the overview shows. They differ on
 * the weekend, when the overview already shows the coming week; the bar still counts today.
 */
function semesterWeek(clock: ClockStatus | null, week: string, currentWeek: string) {
  const now = clock?.current_week
  if (!clock || !now || clock.weeks < 1 || clock.weeks > 30 || now > clock.weeks) return null
  const shift = Math.round(
    (Date.parse(`${week}T12:00:00Z`) - Date.parse(`${currentWeek}T12:00:00Z`)) / 604800000,
  )
  return { now, shown: now + shift, total: clock.weeks }
}

function DateTile({ deadline }: { deadline: string | null }) {
  if (!deadline)
    return (
      <span className="r-wk-date is-none">
        <small>no</small>
        <b>?</b>
        <small>date</small>
      </span>
    )
  return (
    <span className="r-wk-date">
      <small>{dateLabel(deadline, { day: undefined, month: 'short' })}</small>
      <b>{dateLabel(deadline, { day: 'numeric', month: undefined })}</b>
      <small>
        {dateLabel(deadline, {
          day: undefined,
          month: undefined,
          weekday: 'short',
          hour: '2-digit',
          minute: '2-digit',
          hourCycle: 'h23',
        })}
      </small>
    </span>
  )
}

function StatusChip({ task }: { task: Task }) {
  if (task.flags.includes('conflict') || task.conflict)
    return (
      <em className="r-wk-chip is-bad">
        <Icon name="alert" size={13} />
        conflict
      </em>
    )
  if (needsReview(task))
    return (
      <em className="r-wk-chip is-warn">
        <Icon name="spark" size={13} />
        check
      </em>
    )
  if (task.status === 'confirmed')
    return (
      <em className="r-wk-chip is-ok">
        <Icon name="check" size={13} />
        confirmed
      </em>
    )
  return null
}

function TaskRow({ task, now, onOpen }: { task: Task; now: Date; onOpen: (id: string) => void }) {
  const left = task.deadline ? timeLeft(task.deadline, now) : null
  return (
    <li>
      <button
        className="r-wk-row"
        onClick={() => onOpen(task.id)}
        title={task.deadline ? deadlineLabel(task.deadline) : 'No date yet'}
      >
        <DateTile deadline={task.deadline} />
        <span className="r-wk-what">
          <span className="r-wk-title">{task.title}</span>
          <span className="r-wk-meta">
            {task.course_code && <b className="r-wk-course">{task.course_code}</b>}
            {task.submit_where && <span>{task.submit_where}</span>}
            {task.points_max !== null && <span>{task.points_max} pts</span>}
          </span>
        </span>
        <span className="r-wk-side">
          {left && <em className={`r-wk-left is-${left.tone}`}>{left.text}</em>}
          <StatusChip task={task} />
        </span>
      </button>
    </li>
  )
}

function Block(props: {
  id: string
  icon: IconName
  title: string
  tasks: Task[]
  now: Date
  onOpen: (id: string) => void
  tone?: 'main' | 'warn'
}) {
  // An empty list says nothing the zero in the hero tiles has not said already.
  if (!props.tasks.length) return null
  return (
    <section
      id={props.id}
      className={'r-wk-block' + (props.tone ? ` is-${props.tone}` : '')}
      aria-labelledby={`${props.id}-title`}
    >
      <h2 id={`${props.id}-title`}>
        <Icon name={props.icon} size={18} />
        {props.title}
        <span className="r-count">{props.tasks.length}</span>
      </h2>
      <ul>
        {props.tasks.map((task) => (
          <TaskRow key={task.id} task={task} now={props.now} onOpen={props.onOpen} />
        ))}
      </ul>
    </section>
  )
}

function jumpTo(id: string) {
  const target = document.getElementById(id)
  if (!target) return
  if (target instanceof HTMLDetailsElement) target.open = true
  const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  target.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' })
}

function Stat(props: {
  icon: IconName
  value: number
  label: string
  target: string
  tone?: 'warn' | 'bad'
}) {
  const className =
    'r-wk-stat' + (props.value ? (props.tone ? ` is-${props.tone}` : '') : ' is-zero')
  const body = (
    <>
      <Icon name={props.icon} size={18} />
      <strong>{props.value}</strong>
      <span>{props.label}</span>
    </>
  )
  return props.value ? (
    <button type="button" className={className} onClick={() => jumpTo(props.target)}>
      {body}
    </button>
  ) : (
    <div className={className}>{body}</div>
  )
}

export function WeekOverview({ tasks, week, currentWeek, clock, now, onOpen }: Props) {
  const plan = weekPlan(tasks, week)
  const label = weekLabel(clock, week, currentWeek)
  const semester = semesterWeek(clock, week, currentWeek)
  const due = plan.due.length
  const next =
    plan.due.find((t) => t.deadline && Date.parse(t.deadline) >= now.getTime()) ??
    (due ? undefined : plan.coming[0])
  const toCheck = plan.due.filter(needsReview).length
  const isCurrent = week === currentWeek
  const range = `${dateLabel(week, { day: 'numeric', month: 'short' })} – ${dateLabel(
    addDays(week, 6),
    { day: 'numeric', month: 'short' },
  )}`
  return (
    <div className="r-wk">
      <section className={'r-wk-hero' + (due ? '' : ' is-clear')} aria-labelledby="wk-title">
        <div className="r-wk-hero-top">
          <p className="r-eyebrow">
            <Icon name="calendar" size={14} />
            {isCurrent ? 'This week' : week < currentWeek ? 'Past week' : 'Upcoming week'}
            <span aria-hidden="true">·</span>
            {range}
          </p>
          {semester ? (
            <div
              className="r-wk-sem"
              role="img"
              aria-label={`Semester week ${semester.now} of ${semester.total}`}
            >
              <span>
                Week <b>{semester.now}</b> / {semester.total}
              </span>
              <span className="r-wk-sem-track">
                {Array.from({ length: semester.total }, (_, i) => (
                  <i
                    key={i}
                    className={
                      i + 1 < semester.now
                        ? 'is-past'
                        : i + 1 === semester.now
                          ? 'is-now'
                          : i + 1 === semester.shown
                            ? 'is-shown'
                            : ''
                    }
                  />
                ))}
              </span>
            </div>
          ) : (
            label && <span className="r-wk-sem">{label}</span>
          )}
        </div>
        <div className="r-wk-hero-main">
          <div className="r-wk-big">
            {due ? (
              <span className="r-wk-num" aria-hidden="true">
                {due}
              </span>
            ) : (
              <span className="r-wk-clear" aria-hidden="true">
                <Icon name="check" size={46} />
              </span>
            )}
            <div>
              <h1 id="wk-title">
                {due ? (
                  <>
                    <span className="r-sr-only">{due} </span>
                    {due === 1 ? 'task to hand in' : 'tasks to hand in'}
                  </>
                ) : (
                  'Nothing to hand in'
                )}
              </h1>
              {next?.deadline ? (
                <button type="button" className="r-wk-next" onClick={() => onOpen(next.id)}>
                  <Icon name="clock" size={15} />
                  <span>
                    Next <b>{deadlineLabel(next.deadline)}</b>
                  </span>
                  <span className="r-wk-next-title">{next.title}</span>
                </button>
              ) : (
                !due && <p className="r-wk-next is-quiet">A free week. Nothing in sight.</p>
              )}
            </div>
          </div>
          <div className="r-wk-stats">
            <Stat icon="spark" value={toCheck} label="to check" target="wk-due" tone="warn" />
            <Stat
              icon="calendar"
              value={plan.coming.length}
              label="next 2 weeks"
              target="wk-coming"
            />
            <Stat
              icon="alert"
              value={plan.decide.length}
              label="to decide"
              target="wk-decide"
              tone="warn"
            />
            {plan.overdue.length > 0 && (
              <Stat
                icon="clock"
                value={plan.overdue.length}
                label="overdue"
                target="wk-overdue"
                tone="bad"
              />
            )}
          </div>
        </div>
      </section>
      <Block
        id="wk-due"
        icon="clock"
        title={isCurrent ? 'Due this week' : 'Due that week'}
        tasks={plan.due}
        now={now}
        onOpen={onOpen}
        tone="main"
      />
      {(plan.coming.length > 0 || plan.decide.length > 0) && (
        <div
          className={
            'r-wk-columns' + (plan.coming.length && plan.decide.length ? '' : ' is-single')
          }
        >
          <Block
            id="wk-coming"
            icon="calendar"
            title="Next 2 weeks"
            tasks={plan.coming}
            now={now}
            onOpen={onOpen}
          />
          <Block
            id="wk-decide"
            icon="alert"
            title="Needs your decision"
            tasks={plan.decide}
            now={now}
            onOpen={onOpen}
            tone="warn"
          />
        </div>
      )}
      {plan.overdue.length > 0 && (
        <details className="r-wk-overdue" id="wk-overdue">
          <summary>
            <Icon name="clock" size={16} />
            Past deadline, still open <span className="r-count">{plan.overdue.length}</span>
          </summary>
          <ul>
            {plan.overdue.map((task) => (
              <TaskRow key={task.id} task={task} now={now} onOpen={onOpen} />
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
