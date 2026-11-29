import { deadlineLabel, dateLabel, courseThreshold, safeUrl } from '../lib/domain'
import { Icon } from '../components/Icon'
import { Empty, PageTitle } from '../components/common'
import { appNow } from '../lib/clock.ts'
import type { Course, Task } from '../api/types'

export function CoursesView({
  courses,
  tasks,
  onCourse,
}: {
  courses: Course[]
  tasks: Task[]
  onCourse(code: string): void
}) {
  const names = {
    on_track: 'On track',
    at_risk: 'Needs attention',
    failed: 'Below requirement',
    passed: 'Passed',
    unknown: 'Not enough information',
  }
  const now = appNow().getTime()
  // Earliest upcoming deadline among the course's open tasks (same rule as the calendar export).
  const nextDeadline = (course: Course) => {
    const own = tasks.filter((task) => task.course_code === course.code)
    if (!own.length) return course.next_deadline
    const upcoming = own
      .filter(
        (task) =>
          ['proposed', 'confirmed'].includes(task.status) &&
          task.deadline &&
          new Date(task.deadline).getTime() >= now,
      )
      .map((task) => task.deadline!)
      .sort((a, b) => new Date(a).getTime() - new Date(b).getTime())
    return upcoming[0] ?? null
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
            const next = nextDeadline(course)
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
                  <span>{next ? `Next: ${dateLabel(next)}` : 'No upcoming deadline'}</span>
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
