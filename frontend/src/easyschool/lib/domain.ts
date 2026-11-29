import { appNow } from './clock.ts'
import type { Course, Task } from '../api/types.ts'

export const ZONE = 'Europe/Bratislava'
export const kindNames = {
  assignment: 'Assignment',
  test: 'Test',
  exam: 'Exam',
  exam_registration: 'Exam registration',
  project: 'Project',
  other: 'Task',
}
export const sourceNames = {
  course_page: 'Course page',
  moodle: 'Moodle',
  mais: 'MAIS',
  mail: 'School mail',
  timetable: 'Timetable',
}
const partsFormatter = new Intl.DateTimeFormat('en-GB', {
  timeZone: ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
})

export function localParts(date: Date) {
  const values = Object.fromEntries(
    partsFormatter.formatToParts(date).map((p) => [p.type, p.value]),
  )
  return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}`
}
export function localDate(value: string | Date) {
  return localParts(typeof value === 'string' ? new Date(value) : value).slice(0, 10)
}
export function addDays(day: string, amount: number) {
  const date = new Date(`${day}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + amount)
  return date.toISOString().slice(0, 10)
}
export function weekStart(now = appNow(), upcomingWeekend = false) {
  const day = localDate(now)
  const weekday = new Date(`${day}T12:00:00Z`).getUTCDay()
  return addDays(
    day,
    weekday === 0 ? (upcomingWeekend ? 1 : -6) : weekday === 6 && upcomingWeekend ? 2 : 1 - weekday,
  )
}
/** The week the board opens on: the current one, or the coming one on Saturday and Sunday. */
export function focusWeek(now = appNow()) {
  return weekStart(now, true)
}
export function dateLabel(value: string | null, options: Intl.DateTimeFormatOptions = {}) {
  if (!value) return 'No deadline yet'
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: ZONE,
    day: 'numeric',
    month: 'short',
    ...options,
  }).format(new Date(value.length === 10 ? `${value}T12:00:00Z` : value))
}
export function deadlineLabel(value: string | null) {
  return value
    ? dateLabel(value, { weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
    : 'Needs a deadline'
}
export function toLocalInput(value: string | null) {
  return value ? localParts(new Date(value)) : ''
}
export function fromLocalInput(value: string): string | null {
  if (!value) return null
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value))
    throw new Error('Choose a valid date and time.')
  const wall = Date.parse(value + ':00Z')
  if (!Number.isFinite(wall)) throw new Error('Choose a valid date and time.')
  let instant = wall
  for (let i = 0; i < 3; i++) {
    const shown = Date.parse(localParts(new Date(instant)) + ':00Z')
    instant += wall - shown
  }
  if (localParts(new Date(instant)) !== value)
    throw new Error(
      'That local time does not exist because the clocks change. Choose another time.',
    )
  const offset = Math.round((wall - instant) / 60000)
  const sign = offset < 0 ? '-' : '+'
  return `${value}:00${sign}${String(Math.floor(Math.abs(offset) / 60)).padStart(2, '0')}:${String(Math.abs(offset) % 60).padStart(2, '0')}`
}
export function safeUrl(value: string) {
  try {
    const url = new URL(value)
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password
      ? url.href
      : null
  } catch {
    return null
  }
}
export function publicCourseUrl(value: string) {
  const safe = safeUrl(value)
  if (!safe) return null
  const host = new URL(safe).hostname.toLowerCase().replace(/\.$/, '')
  if (
    host === 'localhost' ||
    host.endsWith('.localhost') ||
    host.endsWith('.local') ||
    !host.includes('.') ||
    host.startsWith('[')
  )
    return null
  if (
    /^(0|10|127)\./.test(host) ||
    /^169\.254\./.test(host) ||
    /^192\.168\./.test(host) ||
    /^172\.(1[6-9]|2\d|3[01])\./.test(host)
  )
    return null
  if (
    [...new URL(safe).searchParams.keys()].some((key) =>
      /^(api[_-]?key|access[_-]?token|token|wstoken|password|secret)$/i.test(key),
    )
  )
    return null
  return safe
}
export function needsReview(task: Task) {
  if (task.status === 'confirmed') return Boolean(task.conflict) || task.flags.includes('conflict')
  return (
    task.status === 'proposed' ||
    !task.deadline ||
    task.confidence < 0.6 ||
    Boolean(task.conflict) ||
    !task.evidence.length ||
    task.evidence.some((e) => !e.quote_verified) ||
    task.flags.some((f) => f === 'conflict' || f === 'uncertain')
  )
}
export function courseThreshold(course: Course) {
  const { points_current: current, points_needed: needed, points_max: maximum } = course
  if (
    course.pass_status === 'unknown' ||
    current === null ||
    needed === null ||
    maximum === null ||
    ![current, needed, maximum].every(Number.isFinite) ||
    current < 0 ||
    needed <= 0 ||
    maximum <= 0 ||
    needed > maximum
  )
    return { known: false, remaining: null }
  return { known: true, remaining: Math.max(0, needed - current) }
}
export function inWeek(task: Task, start: string) {
  if (!task.deadline) return task.status === 'proposed'
  const date = localDate(task.deadline)
  return date >= start && date < addDays(start, 7)
}
export interface WeekPlan {
  due: Task[]
  coming: Task[]
  decide: Task[]
  overdue: Task[]
}
/** The week at a glance: due in the week, the two weeks after it, what has no date or has a
 * conflict, and what is past but still open. Done and dismissed tasks are left out. */
export function weekPlan(tasks: Task[], start: string): WeekPlan {
  const open = sortTasks(tasks.filter((t) => !['done', 'dismissed'].includes(t.status)))
  const day = (t: Task) => (t.deadline ? localDate(t.deadline) : null)
  const end = addDays(start, 7)
  const horizon = addDays(start, 21)
  const settled = (t: Task) => !t.flags.includes('conflict') && !t.conflict
  return {
    due: open.filter((t) => settled(t) && day(t) !== null && day(t)! >= start && day(t)! < end),
    coming: open.filter(
      (t) => settled(t) && day(t) !== null && day(t)! >= end && day(t)! < horizon,
    ),
    decide: open.filter((t) => !t.deadline || !settled(t)),
    overdue: open.filter((t) => settled(t) && day(t) !== null && day(t)! < start),
  }
}
/** "Week 11 of 13" for the shown week, from the backend clock (calendar week, Mon–Sun). */
export function weekLabel(
  clock: { current_week: number | null; weeks: number } | null,
  shownWeek: string,
  currentWeek: string,
) {
  if (!clock?.current_week) return null
  const shift = Math.round(
    (Date.parse(`${shownWeek}T12:00:00Z`) - Date.parse(`${currentWeek}T12:00:00Z`)) / 604800000,
  )
  const number = clock.current_week + shift
  if (number < 1) return 'Before the semester'
  if (number > clock.weeks) return 'Exam period'
  return `Week ${number} of ${clock.weeks}`
}
export function sortTasks(tasks: Task[]) {
  return [...tasks].sort(
    (a, b) =>
      (a.deadline ? Date.parse(a.deadline) : Infinity) -
        (b.deadline ? Date.parse(b.deadline) : Infinity) || a.id.localeCompare(b.id),
  )
}
const escapeIcs = (value: string) =>
  value.replace(/\\/g, '\\\\').replace(/\r?\n/g, '\\n').replace(/;/g, '\\;').replace(/,/g, '\\,')
const utcIcs = (value: string) =>
  new Date(value)
    .toISOString()
    .replace(/[-:]/g, '')
    .replace(/\.\d{3}Z$/, 'Z')
export function demoCalendar(tasks: Task[], now = appNow()) {
  const events = tasks
    .filter((task) => ['proposed', 'confirmed'].includes(task.status) && task.deadline)
    .map((task) =>
      [
        'BEGIN:VEVENT',
        `UID:${escapeIcs(task.id)}@easyschool-demo`,
        `DTSTAMP:${utcIcs(now.toISOString())}`,
        `DTSTART:${utcIcs(task.deadline!)}`,
        `SUMMARY:${escapeIcs(`[DEMO] ${task.course_code}: ${task.title}`)}`,
        `DESCRIPTION:${escapeIcs('Synthetic demo task. ' + task.deliverable)}`,
        `LOCATION:${escapeIcs(task.submit_where)}`,
        'END:VEVENT',
      ].join('\r\n'),
    )
  return [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Prorab//EasySchool Demo//EN',
    ...events,
    'END:VCALENDAR',
    '',
  ].join('\r\n')
}
export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
