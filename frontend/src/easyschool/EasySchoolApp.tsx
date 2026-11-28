import { useEffect, useMemo, useState } from 'react'
import { connectApi } from './api'
import { appNow } from './clock'
import { createDemoApi, resetDemoStorage } from './demo'
import {
  addDays,
  dateLabel,
  deadlineLabel,
  download,
  inWeek,
  kindNames,
  localDate,
  needsReview,
  sortTasks,
  weekStart,
} from './domain'
import { Icon, type IconName } from './Icon'
import { TaskDialog } from './TaskDialog'
import { ChangesView, CoursesView, Empty, ReceiptView, RemindersView, SourcesView } from './Views'
import type { EasySchoolApi, SyncResult, Task, TaskPatch, Workspace } from './types'
import './styles.css'

type View = 'week' | 'changes' | 'courses' | 'sources' | 'reminders' | 'receipt'
type Filter = 'todo' | 'review' | 'confirmed' | 'done' | 'dismissed'
interface InstallPrompt extends Event {
  prompt(): Promise<void>
  userChoice: Promise<{ outcome: string }>
}
const emptyWorkspace = (): Workspace => ({
  tasks: [],
  sources: [],
  changes: [],
  courses: [],
  settings: null,
  receipt: null,
})
const navigation: { id: View; name: string; icon: IconName }[] = [
  { id: 'week', name: 'My week', icon: 'grid' },
  { id: 'changes', name: 'What changed', icon: 'changes' },
  { id: 'courses', name: 'My courses', icon: 'book' },
  { id: 'sources', name: 'Sources', icon: 'link' },
  { id: 'reminders', name: 'Reminders', icon: 'bell' },
  { id: 'receipt', name: 'Time well saved', icon: 'receipt' },
]
const messageOf = (err: unknown) =>
  err instanceof Error ? err.message : 'Something went wrong. Please try again.'

export default function EasySchoolApp() {
  const [view, setView] = useState<View>('week')
  const [menu, setMenu] = useState(false)
  const [api, setApi] = useState<EasySchoolApi | null>(null)
  const [connecting, setConnecting] = useState(true)
  const [connection, setConnection] = useState(0)
  const [loadKey, setLoadKey] = useState(0)
  const [workspace, setWorkspace] = useState<Workspace>(emptyWorkspace)
  const [loading, setLoading] = useState(true)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [syncing, setSyncing] = useState(false)
  const [pending, setPending] = useState(false)
  const [syncResult, setSyncResult] = useState<SyncResult | null>(null)
  const [toast, setToast] = useState('')
  const [alert, setAlert] = useState('')
  const [selectedTask, setSelectedTask] = useState<string | null>(null)
  const [week, setWeek] = useState(() => weekStart())
  const [filter, setFilter] = useState<Filter>('todo')
  const [course, setCourse] = useState('')
  const [query, setQuery] = useState('')
  const [day, setDay] = useState<string | null>(null)
  const [allDates, setAllDates] = useState(false)
  const [install, setInstall] = useState<InstallPrompt | null>(null)
  const [calendarNow, setCalendarNow] = useState(() => appNow())
  const [resetConfirm, setResetConfirm] = useState(false)
  const demo = api?.mode === 'demo'
  const busy = connecting || loading || syncing || pending
  useEffect(() => {
    let active = true
    const forceDemo =
      connection === 0 &&
      (import.meta.env.VITE_USE_MOCK === 'true' ||
        new URLSearchParams(location.search).get('demo') === '1')
    connectApi({ base: import.meta.env.VITE_API_BASE || '/api', forceDemo })
      .then((client) => {
        if (!active) return
        setWorkspace(emptyWorkspace())
        setErrors({})
        setSyncResult(null)
        setSelectedTask(null)
        setLoading(true)
        setApi(client)
        setWeek(weekStart())
        setCalendarNow(appNow())
        setConnecting(false)
        if (connection > 0)
          setToast(
            client.mode === 'live'
              ? 'Live workspace connected.'
              : 'The live workspace is not ready yet. You’re still in the demo.',
          )
      })
      .catch((err) => {
        if (active) {
          setAlert(messageOf(err))
          setConnecting(false)
          setLoading(false)
        }
      })
    return () => {
      active = false
    }
  }, [connection])
  useEffect(() => {
    if (!api) return
    let active = true
    Promise.allSettled([
      api.tasks(),
      api.sources(),
      api.changes(),
      api.courses(),
      api.reminders(),
      api.receipt(),
    ] as const).then((results) => {
      if (!active) return
      const [tasks, sources, changes, courses, settings, receipt] = results
      setWorkspace((previous) => ({
        tasks:
          tasks.status === 'fulfilled' && Array.isArray(tasks.value) ? tasks.value : previous.tasks,
        sources:
          sources.status === 'fulfilled' && Array.isArray(sources.value)
            ? sources.value
            : previous.sources,
        changes:
          changes.status === 'fulfilled' && Array.isArray(changes.value)
            ? changes.value
            : previous.changes,
        courses:
          courses.status === 'fulfilled' && Array.isArray(courses.value)
            ? courses.value
            : previous.courses,
        settings: settings.status === 'fulfilled' ? settings.value : previous.settings,
        receipt: receipt.status === 'fulfilled' ? receipt.value : previous.receipt,
      }))
      const nextErrors: Record<string, string> = {}
      const keys = ['tasks', 'sources', 'changes', 'courses', 'settings', 'receipt']
      results.forEach((result, index) => {
        if (result.status === 'rejected') nextErrors[keys[index]] = messageOf(result.reason)
      })
      setErrors(nextErrors)
      setLoading(false)
    })
    return () => {
      active = false
    }
  }, [api, loadKey])
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(''), 5500)
      return () => clearTimeout(timer)
    }
  }, [toast])
  useEffect(() => {
    const handler = (event: Event) => {
      event.preventDefault()
      setInstall(event as InstallPrompt)
    }
    const installed = () => {
      setInstall(null)
      setToast('EasySchool is installed. Your week is one tap away.')
    }
    window.addEventListener('beforeinstallprompt', handler)
    window.addEventListener('appinstalled', installed)
    if (import.meta.env.PROD && 'serviceWorker' in navigator)
      navigator.serviceWorker.register('/sw.js').catch(() => {
        /* The website still works when installation is unavailable. */
      })
    return () => {
      window.removeEventListener('beforeinstallprompt', handler)
      window.removeEventListener('appinstalled', installed)
    }
  }, [])
  useEffect(() => {
    if (!menu) return
    const media = window.matchMedia('(max-width: 800px)')
    if (!media.matches) return
    const previous = document.activeElement as HTMLElement | null
    const sidebar = document.querySelector<HTMLElement>('.r-sidebar')!
    const controls = () => [
      ...sidebar.querySelectorAll<HTMLElement>('a[href],button:not(:disabled)'),
    ]
    sidebar.querySelector<HTMLButtonElement>('.r-sidebar-close')?.focus()
    const close = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        setMenu(false)
      }
      if (event.key === 'Tab') {
        const items = controls(),
          first = items[0],
          last = items[items.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          last?.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          first?.focus()
        }
      }
    }
    const resized = () => {
      if (!media.matches) setMenu(false)
    }
    window.addEventListener('keydown', close)
    media.addEventListener('change', resized)
    return () => {
      window.removeEventListener('keydown', close)
      media.removeEventListener('change', resized)
      if (previous?.isConnected && previous.offsetParent !== null) previous.focus()
    }
  }, [menu])
  useEffect(() => {
    const timer = setInterval(() => setCalendarNow(appNow()), 60000)
    return () => clearInterval(timer)
  }, [])
  const reloadWorkspace = () => {
    setLoading(true)
    setLoadKey((key) => key + 1)
  }
  const reconnect = () => {
    setConnecting(true)
    setAlert('')
    setConnection((value) => value + 1)
  }
  const resetDemo = () => {
    resetDemoStorage()
    setSelectedTask(null)
    setWorkspace(emptyWorkspace())
    setErrors({})
    setSyncResult(null)
    setLoading(true)
    setApi(createDemoApi())
    setResetConfirm(false)
    setToast('Synthetic sample workspace reset. No live data was changed.')
  }
  const navigate = (next: View) => {
    setView(next)
    setMenu(false)
    setAlert('')
  }
  const weekTasks = workspace.tasks.filter((task) => inWeek(task, week))
  const weekActive = weekTasks.filter((task) => !['done', 'dismissed'].includes(task.status))
  const reviewTasks = weekActive.filter(needsReview)
  const confirmed = workspace.tasks.filter((task) => task.status === 'confirmed' && task.deadline)
  const calendarUnsafe = workspace.tasks.some(
    (task) =>
      task.status === 'confirmed' &&
      (!task.deadline || Boolean(task.conflict) || task.flags.includes('conflict')),
  )
  const unseen = workspace.changes.filter((change) => !change.seen)
  const selected = workspace.tasks.find((task) => task.id === selectedTask)
  const visibleTasks = useMemo(
    () =>
      sortTasks(
        workspace.tasks.filter((task) => {
          if ((!allDates && !inWeek(task, week)) || (course && task.course_code !== course))
            return false
          if (day && (!task.deadline || localDate(task.deadline) !== day)) return false
          if (
            query &&
            !`${task.title} ${task.course_name} ${task.course_code}`
              .toLowerCase()
              .includes(query.toLowerCase())
          )
            return false
          if (filter === 'review')
            return !['done', 'dismissed'].includes(task.status) && needsReview(task)
          if (filter === 'todo') return !['done', 'dismissed'].includes(task.status)
          return task.status === filter
        }),
      ),
    [workspace.tasks, week, course, day, query, filter, allDates],
  )
  const updateTask = (task: Task) =>
    setWorkspace((current) => ({
      ...current,
      tasks: current.tasks.some((t) => t.id === task.id)
        ? current.tasks.map((t) => (t.id === task.id ? task : t))
        : [...current.tasks, task],
    }))
  const openTask = async (id: string) => {
    if (workspace.tasks.some((task) => task.id === id)) {
      setSelectedTask(id)
      return
    }
    if (!api) return
    setPending(true)
    try {
      const task = await api.task(id)
      updateTask(task)
      setSelectedTask(id)
    } catch (err) {
      setAlert(messageOf(err))
    } finally {
      setPending(false)
    }
  }
  const patchTask = async (patch: TaskPatch) => {
    if (!api || !selectedTask) return
    setPending(true)
    try {
      const task = await api.patchTask(selectedTask, patch)
      updateTask(task)
      setToast(
        patch.status === 'confirmed'
          ? 'Task confirmed. It’s ready for your calendar.'
          : patch.status === 'done'
            ? 'One less thing to do. Nicely done.'
            : 'Task updated.',
      )
      reloadWorkspace()
    } finally {
      setPending(false)
    }
  }
  const resolve = async (sourceId: string) => {
    if (!api || !selectedTask) return
    setPending(true)
    try {
      updateTask(await api.resolveConflict(selectedTask, sourceId))
      setToast('Deadline resolved. Review and confirm when you’re ready.')
      reloadWorkspace()
    } finally {
      setPending(false)
    }
  }
  const sync = async (ids?: string[]) => {
    if (!api || busy) return
    setSyncing(true)
    setAlert('')
    try {
      const result = await api.sync(ids)
      setSyncResult(result)
      reloadWorkspace()
      const failed = result.sources.filter((source) => source.status === 'error').length
      setToast(
        `${demo ? 'Demo sync' : 'Sync'} complete · ${result.new} new, ${result.changed} changed${failed ? ` · ${failed} source needs attention` : ''}.`,
      )
    } catch (err) {
      setAlert(messageOf(err))
      throw err
    } finally {
      setSyncing(false)
    }
  }
  const sourceAction = async (action: () => Promise<unknown>) => {
    setPending(true)
    try {
      await action()
      reloadWorkspace()
    } finally {
      setPending(false)
    }
  }
  const exportCalendar = async () => {
    if (!api || calendarUnsafe) return
    setPending(true)
    try {
      download(
        await api.calendar(),
        demo ? 'easyschool-demo-calendar.ics' : 'easyschool-calendar.ics',
      )
      setToast(
        demo
          ? 'Demo calendar downloaded. Only confirmed sample tasks are included.'
          : 'Calendar downloaded. Only confirmed tasks are included.',
      )
    } catch (err) {
      setAlert(messageOf(err))
    } finally {
      setPending(false)
    }
  }
  const nextStep = reviewTasks.find((task) => task.flags.includes('conflict')) ?? reviewTasks[0]
  const today = localDate(calendarNow)
  const thisWeek = weekStart(calendarNow, false)
  const sectionError =
    view === 'week' ? errors.tasks : view === 'reminders' ? errors.settings : errors[view]

  return (
    <div className="easyschool-app">
      {menu && (
        <button
          className="r-nav-scrim"
          aria-label="Close navigation"
          onClick={() => setMenu(false)}
        />
      )}
      <aside
        className={'r-sidebar ' + (menu ? 'is-open' : '')}
        role={menu ? 'dialog' : undefined}
        aria-modal={menu || undefined}
        aria-label={menu ? 'Navigation' : undefined}
      >
        <button
          className="r-icon-button r-sidebar-close"
          aria-label="Close navigation menu"
          onClick={() => setMenu(false)}
        >
          <Icon name="close" />
        </button>
        <a
          className="r-brand"
          href="#"
          onClick={(event) => {
            event.preventDefault()
            navigate('week')
          }}
          aria-label="EasySchool home"
        >
          <span className="r-brand-symbol">
            <Icon name="easyschool" size={27} />
          </span>
          <span>
            EasySchool<span className="r-brand-dot">.</span>
          </span>
        </a>
        <div className="r-workspace-label">
          <span className="r-avatar">JK</span>
          <div>
            <strong>Jana’s workspace</strong>
            <small>FEI TUKE · synthetic persona</small>
          </div>
          <Icon name="chevron" size={14} />
        </div>
        <div className="r-nav-label">YOUR LITTLE OVERVIEW</div>
        <nav aria-label="Main navigation">
          {navigation.map((item) => (
            <button
              className={'r-nav-item ' + (view === item.id ? 'is-active' : '')}
              key={item.id}
              onClick={() => navigate(item.id)}
              aria-current={view === item.id ? 'page' : undefined}
            >
              <Icon name={item.icon} size={19} />
              <span>{item.name}</span>
              {item.id === 'changes' && unseen.length > 0 && <b>{unseen.length}</b>}
              {view === item.id && item.id !== 'changes' && <span className="r-nav-current" />}
            </button>
          ))}
        </nav>
        <div className="r-sidebar-bottom">
          <div className="r-sidebar-art" aria-hidden="true">
            <span />
            <span />
            <span />
            <i />
          </div>
          <h3>
            Fewer tabs.
            <br />A little more headspace.
          </h3>
          <p>
            Your sources in one place.
            <br />
            The final say stays with you.
          </p>
          <div className="r-sidebar-foot">
            <span className="r-small-easyschool">
              <Icon name="easyschool" size={15} />
            </span>
            MADE FOR YOUR SCHOOL WEEK
          </div>
        </div>
      </aside>
      <div className="r-main-shell" inert={menu}>
        <header className="r-topbar">
          <div className="r-topbar-left">
            <button
              className="r-icon-button r-mobile-menu"
              aria-label="Open navigation"
              aria-expanded={menu}
              onClick={() => setMenu(!menu)}
            >
              <Icon name="menu" />
            </button>
            <span className="r-breadcrumb">
              My workspace <span>/</span>{' '}
              <strong>{navigation.find((item) => item.id === view)?.name}</strong>
            </span>
          </div>
          <div className="r-topbar-actions">
            {install && (
              <button
                className="r-button r-small r-install"
                onClick={async () => {
                  await install.prompt()
                  const choice = await install.userChoice
                  if (choice.outcome === 'accepted') setInstall(null)
                }}
              >
                <Icon name="download" size={14} />
                Install EasySchool
              </button>
            )}
            <span className={'r-connection ' + (demo ? 'is-demo' : 'is-live')}>
              <i />
              {connecting ? 'Connecting' : demo ? 'Demo workspace' : 'Live workspace'}
            </span>
            <span className="r-header-avatar" title="Jana · synthetic student persona">
              JK
            </span>
          </div>
        </header>
        {demo && (
          <div className="r-demo-banner">
            <span>
              <Icon name="spark" size={15} />
              <strong>Interactive demo</strong>
              <span>Synthetic student data. Changes stay in this demo.</span>
            </span>
            <div className="r-demo-actions">
              {resetConfirm ? (
                <>
                  <span>Reset sample data?</span>
                  <button disabled={busy} onClick={resetDemo}>
                    Reset demo
                  </button>
                  <button onClick={() => setResetConfirm(false)}>Cancel</button>
                </>
              ) : (
                <button disabled={busy} onClick={() => setResetConfirm(true)}>
                  Reset demo
                </button>
              )}
              <button onClick={reconnect} disabled={busy}>
                Connect live workspace <Icon name="arrow" size={13} />
              </button>
            </div>
          </div>
        )}
        {demo && api?.connectionNotice && (
          <p className="r-connection-note" role="status">
            {api.connectionNotice}
          </p>
        )}
        <main className="r-main">
          <div className="r-page-actions">
            <span>
              <Icon name="shield" size={14} />
              Sources first. Your decision, always.
            </span>
            <div>
              <button
                className="r-button r-export"
                onClick={exportCalendar}
                disabled={busy || !confirmed.length || calendarUnsafe}
                title={
                  calendarUnsafe
                    ? 'Resolve conflicts and missing deadlines on confirmed tasks before exporting.'
                    : confirmed.length
                      ? 'Export confirmed tasks to an .ics calendar'
                      : 'Confirm a task to include it in your calendar'
                }
              >
                <Icon name="calendar" size={16} />
                Export calendar
              </button>
              <button
                className="r-button r-primary"
                disabled={busy || !workspace.sources.length}
                onClick={() => {
                  void sync().catch(() => {})
                }}
              >
                <Icon name="sync" size={16} className={syncing ? 'r-spin' : ''} />
                {syncing
                  ? 'Checking your sources…'
                  : demo
                    ? 'Sync demo sources'
                    : 'Sync all sources'}
              </button>
            </div>
          </div>
          {alert && (
            <div className="r-error" role="alert">
              <Icon name="alert" size={17} />
              <span>{alert}</span>
              <button
                className="r-icon-button"
                aria-label="Dismiss error"
                onClick={() => setAlert('')}
              >
                <Icon name="close" size={15} />
              </button>
            </div>
          )}
          {sectionError && (
            <div className="r-error" role="alert">
              <Icon name="alert" size={17} />
              <span>{sectionError}</span>
              <button className="r-text-button" disabled={busy} onClick={() => reloadWorkspace()}>
                Retry
              </button>
            </div>
          )}
          {connecting || (loading && !workspace.tasks.length && !sectionError) ? (
            <div className="r-loading" role="status">
              <Icon name="easyschool" size={35} className="r-pulse" />
              <h2>Finding your overview</h2>
              <p>Bringing the important things into one place…</p>
              <div className="r-loading-bars">
                <span />
                <span />
                <span />
              </div>
            </div>
          ) : (
            <>
              {view === 'week' && (
                <>
                  <section className="r-week-heading">
                    <div className="r-page-title">
                      <div className="r-eyebrow">A LITTLE CLARITY FOR THE DAYS AHEAD</div>
                      <h1>
                        Your week,
                        <br />
                        in a good place<span>.</span>
                      </h1>
                      <p>Everything you need to do. Without the five-tab shuffle.</p>
                      <div className="r-week-label">
                        <Icon name="calendar" size={15} />
                        {dateLabel(week, { day: 'numeric', month: 'long' })} –{' '}
                        {dateLabel(addDays(week, 6), {
                          day: 'numeric',
                          month: 'long',
                          year: 'numeric',
                        })}
                        <span>Bratislava time</span>
                      </div>
                    </div>
                    <div className="r-focus-card">
                      <div className="r-focus-art" aria-hidden="true">
                        <i />
                        <i />
                        <i />
                        <b />
                        <span />
                      </div>
                      <span className="r-eyebrow">YOUR NEXT SMALL STEP</span>
                      <h2>
                        {nextStep?.flags.includes('conflict')
                          ? 'Two sources.\nOne deadline to settle.'
                          : nextStep
                            ? 'A quick look.\nThen one less worry.'
                            : 'A little breathing room.'}
                      </h2>
                      <p>
                        {nextStep
                          ? nextStep.flags.includes('conflict')
                            ? 'The teacher’s message and the portal disagree. Check the quotes before you plan.'
                            : 'Review the original source and make this task part of your plan.'
                          : 'No tasks need your review in this week’s overview.'}
                      </p>
                      {nextStep ? (
                        <button onClick={() => openTask(nextStep.id)}>
                          Review task <Icon name="arrow" size={15} />
                        </button>
                      ) : (
                        <button onClick={() => navigate('sources')}>
                          Check your sources <Icon name="arrow" size={15} />
                        </button>
                      )}
                    </div>
                  </section>
                  <section className="r-stats" aria-label="Weekly task statistics">
                    <div>
                      <span className="r-stat-icon r-mint">
                        <Icon name="grid" />
                      </span>
                      <span>
                        <small>ON YOUR LIST</small>
                        <strong>
                          {weekActive.length}
                          <em>things to do</em>
                        </strong>
                      </span>
                      <i>
                        {week === thisWeek
                          ? 'This week'
                          : week === addDays(thisWeek, 7)
                            ? 'Next week'
                            : 'Selected week'}
                      </i>
                    </div>
                    <div>
                      <span className="r-stat-icon r-sand">
                        <Icon name="alert" />
                      </span>
                      <span>
                        <small>A QUICK HUMAN CHECK</small>
                        <strong>
                          {reviewTasks.length}
                          <em>to review</em>
                        </strong>
                      </span>
                    </div>
                    <div>
                      <span className="r-stat-icon r-lilac">
                        <Icon name="check" />
                      </span>
                      <span>
                        <small>READY FOR YOUR CALENDAR</small>
                        <strong>
                          {weekActive.filter((task) => task.status === 'confirmed').length}
                          <em>confirmed</em>
                        </strong>
                      </span>
                    </div>
                  </section>
                  <div className="r-overview-layout">
                    <section className="r-board" aria-labelledby="coming-up-title">
                      <div className="r-section-heading">
                        <div>
                          <h2 id="coming-up-title">
                            {allDates ? 'All tasks' : 'Coming up'}
                            <span className="r-count">{visibleTasks.length}</span>
                          </h2>
                          <p>The important things, in the order they’re due.</p>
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
                              setWeek(weekStart())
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
                                (day === value ? 'is-selected ' : '') +
                                (today === value ? 'is-today' : '')
                              }
                              aria-pressed={day === value}
                              aria-label={
                                dateLabel(value, { weekday: 'long' }) + `, ${count} tasks`
                              }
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
                          {[...new Set(workspace.tasks.map((task) => task.course_code))]
                            .sort()
                            .map((code) => (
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
                            aria-label={
                              (task.status === 'proposed' ? 'Review ' : 'View ') + task.title
                            }
                          >
                            <span
                              className={
                                'r-task-state ' +
                                (task.status === 'confirmed' || task.status === 'done'
                                  ? 'is-confirmed'
                                  : '')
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
                                {task.flags.includes('new') && (
                                  <span className="r-task-tag r-mint">New</span>
                                )}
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
                                {task.flags.includes('conflict') ? (
                                  <span className="r-task-issue">
                                    <Icon name="alert" size={12} />
                                    Sources disagree
                                  </span>
                                ) : task.flags.includes('uncertain') ? (
                                  <span className="r-task-issue">
                                    <Icon name="spark" size={12} />
                                    Needs your verification
                                  </span>
                                ) : task.status === 'confirmed' ? (
                                  <span className="r-task-good">Confirmed by you</span>
                                ) : task.status === 'done' ? (
                                  <span className="r-task-good">
                                    Done ·{' '}
                                    {task.submission_status === 'submitted'
                                      ? 'submitted'
                                      : 'marked complete'}
                                  </span>
                                ) : (
                                  <span>
                                    {task.evidence.length}{' '}
                                    {task.evidence.length === 1 ? 'source' : 'sources'} to check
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
                          title={
                            filter === 'done' ? 'A clean slate, for now' : 'Nothing in this view'
                          }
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
                        <p>A single overview, built from the original sources.</p>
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
                        {errors.sources && (
                          <p className="r-panel-error">Sources could not be refreshed.</p>
                        )}
                        <button
                          className="r-text-button r-aside-link"
                          onClick={() => navigate('sources')}
                        >
                          Manage sources <Icon name="arrow" size={14} />
                        </button>
                      </section>
                      <section className="r-aside-panel r-changes-preview">
                        <div className="r-section-heading">
                          <h3>A quick heads-up</h3>
                          <Icon name="changes" size={17} />
                        </div>
                        {unseen.length ? (
                          <>
                            <strong>
                              {unseen.length} {unseen.length === 1 ? 'change' : 'changes'} since
                              your last look
                            </strong>
                            <p>Small updates can make a big difference to your week.</p>
                            <button className="r-text-button" onClick={() => navigate('changes')}>
                              See what changed <Icon name="arrow" size={14} />
                            </button>
                          </>
                        ) : (
                          <p>You’re caught up. New changes will appear after your next sync.</p>
                        )}
                      </section>
                      <section className="r-calendar-note">
                        <span>
                          <Icon name="calendar" size={19} />
                        </span>
                        <h3>One plan. Your calendar.</h3>
                        <p>
                          Confirmed tasks are ready to export. Uncertain ones stay here until you’ve
                          checked them.
                        </p>
                        <button
                          className="r-text-button"
                          disabled={busy || !confirmed.length}
                          onClick={exportCalendar}
                        >
                          {confirmed.length} ready to export <Icon name="arrow" size={13} />
                        </button>
                      </section>
                    </aside>
                  </div>
                  {syncResult && (
                    <div className="r-sync-receipt" role="status">
                      <Icon name="check" size={16} />
                      <span>
                        Last {demo ? 'demo ' : ''}sync: {syncResult.new} new · {syncResult.changed}{' '}
                        changed · {syncResult.conflicts} conflicts ·{' '}
                        {(syncResult.duration_ms / 1000).toFixed(1)} seconds
                        {demo ? ' (simulated)' : ''}
                      </span>
                      <button className="r-text-button" onClick={() => navigate('sources')}>
                        Source details
                      </button>
                    </div>
                  )}
                </>
              )}
              {view === 'changes' && (
                <ChangesView
                  changes={workspace.changes}
                  sources={workspace.sources}
                  busy={busy}
                  onOpen={(id) => void openTask(id)}
                  onSeen={(ids) =>
                    sourceAction(async () => {
                      await api!.markSeen(ids)
                      setWorkspace((current) => ({
                        ...current,
                        changes: current.changes.map((change) =>
                          ids.includes(change.id) ? { ...change, seen: true } : change,
                        ),
                      }))
                    })
                  }
                />
              )}
              {view === 'sources' && (
                <SourcesView
                  sources={workspace.sources}
                  demo={demo}
                  busy={busy}
                  onAdd={(name, url) =>
                    sourceAction(() => api!.addSource({ type: 'course_page', name, url }))
                  }
                  onDelete={(id) => sourceAction(() => api!.deleteSource(id))}
                  onSync={(ids) => sync(ids)}
                />
              )}
              {view === 'courses' && (
                <CoursesView
                  courses={workspace.courses}
                  onCourse={(code) => {
                    setAllDates(true)
                    setQuery('')
                    setCourse(code)
                    setDay(null)
                    setFilter('todo')
                    navigate('week')
                  }}
                />
              )}
              {view === 'reminders' &&
                (workspace.settings ? (
                  <RemindersView
                    key={api?.mode}
                    settings={workspace.settings}
                    courses={workspace.courses}
                    busy={busy}
                    demo={demo}
                    onSave={(settings) =>
                      sourceAction(async () => {
                        const saved = await api!.saveReminders(settings)
                        setWorkspace((current) => ({ ...current, settings: saved }))
                      })
                    }
                    onTest={() =>
                      sourceAction(async () => {
                        const result = await api!.notify()
                        if (!result.sent)
                          throw new Error(
                            'The notification was not sent. Check the channel configuration.',
                          )
                        setToast(
                          demo
                            ? 'Demo notification simulated. Nothing was sent to Discord.'
                            : 'Test notification sent to the configured Discord channel.',
                        )
                      })
                    }
                  />
                ) : (
                  <Empty icon="bell" title="Reminder settings are unavailable">
                    Retry when the workspace is ready.
                  </Empty>
                ))}
              {view === 'receipt' &&
                (workspace.receipt ? (
                  <ReceiptView receipt={workspace.receipt} demo={demo} />
                ) : (
                  <Empty icon="receipt" title="Your receipt is not ready yet">
                    Sync your workspace to retrieve the available measurements.
                  </Empty>
                ))}
            </>
          )}
          <footer className="r-app-footer">
            <span>
              <Icon name="easyschool" size={16} />
              EasySchool<span>by team Prorab</span>
            </span>
            <span>
              {demo
                ? 'DEMO · All student data is synthetic'
                : 'Public pages + simulated private portals'}
              <i />
              Europe/Bratislava
            </span>
          </footer>
        </main>
      </div>
      {selected && (
        <TaskDialog
          key={selected.id}
          task={selected}
          sources={workspace.sources}
          busy={busy}
          onClose={() => setSelectedTask(null)}
          onPatch={patchTask}
          onResolve={resolve}
        />
      )}
      {toast && (
        <div className="r-toast" role="status">
          <Icon name="check" size={17} />
          <span>{toast}</span>
          <button
            className="r-icon-button"
            aria-label="Dismiss notification"
            onClick={() => setToast('')}
          >
            <Icon name="close" size={14} />
          </button>
        </div>
      )}
    </div>
  )
}
