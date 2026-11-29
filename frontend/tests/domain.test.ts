import test from 'node:test'
import assert from 'node:assert/strict'
import {
  addDays,
  courseThreshold,
  demoCalendar,
  focusWeek,
  fromLocalInput,
  inWeek,
  localDate,
  publicCourseUrl,
  needsReview,
  safeUrl,
  weekLabel,
  weekPlan,
  weekStart,
} from '../src/easyschool/lib/domain.ts'
import { createFixtures } from '../src/easyschool/api/fixtures.ts'
import { createDemoApi } from '../src/easyschool/api/demo.ts'

const now = new Date('2026-11-28T14:00:00Z')

test('missing or unverified course rules never become a satisfied threshold', () => {
  const course = createFixtures(now).courses[0]
  assert.deepEqual(courseThreshold(course), { known: true, remaining: 7 })
  assert.deepEqual(courseThreshold({ ...course, points_needed: null }), {
    known: false,
    remaining: null,
  })
  assert.deepEqual(courseThreshold({ ...course, points_needed: 0, points_max: 0 }), {
    known: false,
    remaining: null,
  })
  assert.deepEqual(courseThreshold({ ...course, pass_status: 'unknown', points_current: 40 }), {
    known: false,
    remaining: null,
  })
  assert.deepEqual(courseThreshold({ ...course, points_current: 25 }), {
    known: true,
    remaining: 0,
  })
})

test('low confidence and unmatched evidence require review even when a producer omits the flag', () => {
  const confirmed = createFixtures(now).tasks.find((task) => task.status === 'confirmed')!
  const task = { ...confirmed, status: 'proposed' as const }
  assert.equal(needsReview({ ...task, confidence: 0.4, flags: [] }), true)
  assert.equal(needsReview({ ...task, evidence: [], flags: [] }), true)
  assert.equal(
    needsReview({
      ...task,
      evidence: task.evidence.map((e) => ({ ...e, quote_verified: false })),
      flags: [],
    }),
    true,
  )
  assert.equal(needsReview({ ...confirmed, flags: [] }), false)
})

test('a confirmed task needs review only while it has a conflict', () => {
  const task = createFixtures(now).tasks.find((task) => task.status === 'confirmed')!
  const low = { ...task, confidence: 0.3, evidence: [], deadline: null }
  assert.equal(needsReview({ ...low, flags: ['uncertain'] }), false)
  assert.equal(needsReview({ ...low, flags: ['conflict'] }), true)
})

test('Bratislava dates keep the local date and correct winter/summer offset', () => {
  assert.equal(fromLocalInput('2026-12-03T23:59'), '2026-12-03T23:59:00+01:00')
  assert.equal(fromLocalInput('2026-07-03T23:59'), '2026-07-03T23:59:00+02:00')
  assert.equal(localDate('2026-11-29T23:30:00Z'), '2026-11-30')
  assert.equal(fromLocalInput(''), null)
  assert.throws(() => fromLocalInput('2027-03-28T02:30'), /does not exist/)
  assert.throws(() => fromLocalInput('2026-02-31T10:00'))
})

test('week navigation handles weekends and year boundaries in school timezone', () => {
  // calendar weeks: Saturday and Sunday still belong to the week that started on Monday
  assert.equal(weekStart(now), '2026-11-23')
  assert.equal(weekStart(new Date('2026-11-29T10:00:00Z')), '2026-11-23')
  assert.equal(weekStart(new Date('2026-11-30T07:00:00Z')), '2026-11-30')
  assert.equal(weekStart(now, true), '2026-11-30')
  // the board opens on the coming week on Saturday and Sunday, so the weekend plans ahead
  assert.equal(focusWeek(new Date('2026-11-29T10:00:00Z')), '2026-11-30')
  assert.equal(focusWeek(new Date('2026-11-25T10:00:00Z')), '2026-11-23')
  assert.equal(addDays('2026-12-28', 7), '2027-01-04')
  const task = createFixtures(now).tasks[0]
  assert.equal(inWeek(task, focusWeek(now)), true)
  assert.equal(inWeek(task, '2026-12-07'), false)
})

test('source links reject scripts and embedded credentials; public inputs reject private targets', () => {
  for (const url of [
    'javascript:alert(1)',
    'data:text/html,hello',
    'https://user:password@example.com',
  ])
    assert.equal(safeUrl(url), null)
  for (const url of [
    'http://127.0.0.1/a',
    'http://2130706433/a',
    'http://192.168.1.1',
    'http://10.0.0.2',
    'http://172.20.0.1',
    'http://localhost',
    'http://site.local',
    'http://[::1]',
    'https://example.com/?token=secret',
  ])
    assert.equal(publicCourseUrl(url), null)
  assert.equal(
    publicCourseUrl('https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html'),
    'https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html',
  )
  assert.ok(safeUrl('http://localhost:8100/mail/#msg-12'))
})

test('conflicted tasks require a source choice before confirmation; calendar has every open task', async () => {
  const api = createDemoApi({ now, storage: null, delay: 0 })
  await assert.rejects(api.patchTask('demo_rest', { status: 'confirmed' }), /Resolve/)
  await assert.rejects(api.resolveConflict('demo_rest', 'wrong-source'), /Choose/)
  const resolved = await api.resolveConflict('demo_rest', 'src_mail')
  assert.equal(resolved.conflict, null)
  assert.equal(resolved.status, 'proposed')
  assert.ok(!resolved.flags.includes('conflict'))
  await api.patchTask('demo_rest', { status: 'confirmed' })
  await api.patchTask('demo_lab', { status: 'dismissed' })
  const ics = await (await api.calendar()).text()
  assert.match(ics, /demo_rest@easyschool-demo/)
  assert.match(ics, /demo_ui@easyschool-demo/, 'proposed tasks with a deadline are in')
  assert.doesNotMatch(ics, /demo_lab@easyschool-demo/, 'dismissed tasks are out')
})

test('calendar escapes injected fields instead of creating new calendar properties', () => {
  const task = createFixtures(now).tasks.find((task) => task.status === 'confirmed')!
  task.title = 'A\r\nATTENDEE:someone@example.com;extra,part'
  const calendar = demoCalendar([task], now)
  assert.ok(calendar.includes('A\\nATTENDEE:someone@example.com\\;extra\\,part'))
  assert.ok(!calendar.includes('\r\nATTENDEE:'))
  task.status = 'done'
  assert.ok(!demoCalendar([task], now).includes('BEGIN:VEVENT'))
})

test('demo sync preserves tasks after a source failure and records a real sample change', async () => {
  const api = createDemoApi({ now, storage: null, delay: 0 })
  const before = await api.tasks()
  const sync = await api.sync()
  assert.equal(sync.changed, 1)
  assert.equal(sync.sources.filter((source) => source.status === 'error').length, 1)
  assert.equal((await api.tasks()).length, before.length)
  assert.equal((await api.changes())[0].kind, 'deadline_changed')
  assert.equal((await api.sync()).changed, 0)
  assert.equal(
    (await api.receipt()).items.every((item) => item.kind === 'simulated'),
    true,
  )
})

test('demo sync sends a confirmed task with a moved deadline back to review', async () => {
  const api = createDemoApi({ now, storage: null, delay: 0 })
  await api.patchTask('demo_ui', { status: 'confirmed' })
  await api.sync()
  const task = await api.task('demo_ui')
  assert.equal(task.status, 'proposed')
  assert.ok(task.flags.includes('changed'))
})

test('demo state persists locally and does not modify exported objects by reference', async () => {
  const saved = new Map<string, string>()
  const storage = {
    getItem: (key: string) => saved.get(key) ?? null,
    setItem: (key: string, value: string) => {
      saved.set(key, value)
    },
  }
  const api = createDemoApi({ now, storage, delay: 0 })
  const tasks = await api.tasks()
  tasks[0].title = 'Local accidental mutation'
  assert.notEqual((await api.tasks())[0].title, tasks[0].title)
  await api.patchTask('demo_ui', { title: 'My reviewed title' })
  const reopened = createDemoApi({ now, storage, delay: 0 })
  assert.equal((await reopened.task('demo_ui')).title, 'My reviewed title')
  const settings = await reopened.reminders()
  settings.quiet_hours.from = '21:00'
  await reopened.saveReminders(settings)
  assert.equal(
    (await createDemoApi({ now, storage, delay: 0 }).reminders()).quiet_hours.from,
    '21:00',
  )
})

test('week plan: due this week, the two weeks after, decisions and overdue', () => {
  const base = createFixtures(now).tasks[0]
  const t = (id: string, deadline: string | null, extra: Partial<typeof base> = {}) => ({
    ...base,
    id,
    deadline,
    status: 'proposed' as const,
    flags: [] as typeof base.flags,
    conflict: null,
    ...extra,
  })
  const plan = weekPlan(
    [
      t('due', '2026-12-02T09:10:00+01:00'),
      t('soon', '2026-12-10T23:59:00+01:00'),
      t('far', '2027-01-20T23:59:00+01:00'),
      t('nodate', null),
      t('clash', '2026-12-03T23:59:00+01:00', { flags: ['conflict'] }),
      t('late', '2026-11-23T00:00:00+01:00'),
      t('done', '2026-12-01T12:00:00+01:00', { status: 'done' }),
    ],
    '2026-11-30',
  )
  const ids = (list: { id: string }[]) => list.map((x) => x.id)
  assert.deepEqual(ids(plan.due), ['due'])
  assert.deepEqual(ids(plan.coming), ['soon'])
  assert.deepEqual(ids(plan.decide).sort(), ['clash', 'nodate'])
  assert.deepEqual(ids(plan.overdue), ['late'])
})

test('week label follows the backend clock and the shown week', () => {
  const clock = { current_week: 11, weeks: 13 }
  assert.equal(weekLabel(clock, '2026-11-30', '2026-11-30'), 'Week 11 of 13')
  assert.equal(weekLabel(clock, '2026-12-07', '2026-11-30'), 'Week 12 of 13')
  assert.equal(weekLabel(clock, '2026-12-21', '2026-11-30'), 'Exam period')
  assert.equal(weekLabel(null, '2026-11-30', '2026-11-30'), null)
  // Sunday 29 Nov is still week 10: the coming week the board shows is week 11, not this week
  const sunday = new Date('2026-11-29T10:00:00Z')
  assert.equal(
    weekLabel({ current_week: 10, weeks: 13 }, focusWeek(sunday), weekStart(sunday)),
    'Week 11 of 13',
  )
})
