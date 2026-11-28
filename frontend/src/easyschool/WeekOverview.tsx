import {
  addDays,
  dateLabel,
  deadlineLabel,
  needsReview,
  teachingWeekLabel,
  weekPlan,
} from './domain'
import { Icon } from './Icon'
import type { ClockStatus, Task } from './types'

interface Props {
  tasks: Task[]
  week: string
  currentWeek: string
  clock: ClockStatus | null
  now: Date
  onOpen: (id: string) => void
}

function TaskRow({ task, onOpen }: { task: Task; onOpen: (id: string) => void }) {
  const quote = task.evidence[0]?.quote
  const check = needsReview(task)
  return (
    <li>
      <button className="r-wk-row" onClick={() => onOpen(task.id)}>
        <span className="r-wk-when">
          {task.deadline ? deadlineLabel(task.deadline) : 'No date yet'}
        </span>
        <span className="r-wk-what">
          <span className="r-wk-title">
            {task.course_code && <b>{task.course_code}</b>}
            {task.title}
          </span>
          <span className="r-wk-meta">
            {task.submit_where && <span>{task.submit_where}</span>}
            {quote && <q>{quote.length > 90 ? quote.slice(0, 88) + '…' : quote}</q>}
          </span>
        </span>
        <span className="r-wk-side">
          {task.points_max !== null && <strong>{task.points_max} pts</strong>}
          {task.flags.includes('conflict') ? (
            <em className="r-wk-flag is-conflict">conflict</em>
          ) : check ? (
            <em className="r-wk-flag">check</em>
          ) : task.status === 'confirmed' ? (
            <em className="r-wk-flag is-ok">confirmed</em>
          ) : null}
        </span>
      </button>
    </li>
  )
}

function Block(props: {
  title: string
  hint: string
  tasks: Task[]
  empty: string
  onOpen: (id: string) => void
  tone?: 'main' | 'warn'
}) {
  return (
    <section className={'r-wk-block' + (props.tone ? ` is-${props.tone}` : '')}>
      <header>
        <h2>
          {props.title} <span className="r-count">{props.tasks.length}</span>
        </h2>
        <p>{props.hint}</p>
      </header>
      {props.tasks.length ? (
        <ul>
          {props.tasks.map((task) => (
            <TaskRow key={task.id} task={task} onOpen={props.onOpen} />
          ))}
        </ul>
      ) : (
        <p className="r-wk-empty">{props.empty}</p>
      )}
    </section>
  )
}

export function WeekOverview({ tasks, week, currentWeek, clock, now, onOpen }: Props) {
  const plan = weekPlan(tasks, week)
  const label = teachingWeekLabel(clock, week, currentWeek)
  const next = plan.due.find((t) => t.deadline && Date.parse(t.deadline) >= now.getTime())
  const toCheck = plan.due.filter(needsReview).length
  const isCurrent = week === currentWeek
  return (
    <div className="r-wk">
      <section className="r-wk-head" aria-labelledby="wk-title">
        <div>
          <div className="r-eyebrow">
            {isCurrent ? 'THIS WEEK' : week < currentWeek ? 'PAST WEEK' : 'UPCOMING WEEK'}
          </div>
          <h1 id="wk-title">{label ?? 'Your week'}</h1>
          <p className="r-wk-range">
            <Icon name="calendar" size={15} />
            {dateLabel(week, { day: 'numeric', month: 'short' })} –{' '}
            {dateLabel(addDays(week, 6), { day: 'numeric', month: 'short', year: 'numeric' })}
          </p>
        </div>
        <p className="r-wk-summary">
          <strong>{plan.due.length}</strong> to hand in
          <span>·</span>
          <strong>{toCheck}</strong> to check
          {next && (
            <>
              <span>·</span>
              next: <strong>{deadlineLabel(next.deadline)}</strong>
            </>
          )}
        </p>
      </section>
      <Block
        title={isCurrent ? 'Due this week' : 'Due that week'}
        hint="What to hand in, by when and where – with the sentence it comes from."
        tasks={plan.due}
        empty="Nothing due this week. Enjoy it, or get ahead below."
        onOpen={onOpen}
        tone="main"
      />
      <div className="r-wk-columns">
        <Block
          title="Coming up"
          hint="The two weeks after this one."
          tasks={plan.coming}
          empty="Nothing in the next two weeks."
          onOpen={onOpen}
        />
        <Block
          title="Needs your decision"
          hint="No date yet, or sources disagree."
          tasks={plan.decide}
          empty="Nothing to decide."
          onOpen={onOpen}
          tone="warn"
        />
      </div>
      {plan.overdue.length > 0 && (
        <details className="r-wk-overdue">
          <summary>
            Past deadline, still open <span className="r-count">{plan.overdue.length}</span>
          </summary>
          <ul>
            {plan.overdue.map((task) => (
              <TaskRow key={task.id} task={task} onOpen={onOpen} />
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
