import { useEffect, useMemo, useState } from 'react'
import { connectApi } from './api/client'
import { DiscordPanel } from './account/DiscordPanel'
import { EmailPanel } from './account/EmailPanel'
import { PortalsPanel } from './account/PortalsPanel'
import { SubscriptionsPanel } from './account/SubscriptionsPanel'
import type { Me } from './api/account'
import { appNow } from './lib/clock'
import { createDemoApi, resetDemoStorage } from './api/demo'
import { download, inWeek, localDate, needsReview, sortTasks, focusWeek } from './lib/domain'
import { Icon } from './components/Icon'
import { TaskDialog } from './components/TaskDialog'
import { Empty } from './components/common'
import { ChangesView } from './pages/ChangesPage'
import { CoursesView } from './pages/CoursesPage'
import { ReceiptView } from './pages/ReceiptPage'
import { RemindersView } from './pages/RemindersPage'
import { SourcesView } from './pages/SourcesPage'
import type {
  ClockStatus,
  EasySchoolApi,
  SyncResult,
  Task,
  TaskPatch,
  Workspace,
} from './api/types'
import './styles/base.css'
import './styles/theme.css'
import { Sidebar } from './layout/Sidebar'
import { navigation, type Filter, type View } from './layout/navigation'
import { WeekPage } from './pages/WeekPage'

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
const messageOf = (err: unknown) =>
  err instanceof Error ? err.message : 'Something went wrong. Please try again.'

export default function EasySchoolApp({
  me = null,
  onLogout,
}: {
  me?: Me | null
  onLogout?: () => void
}) {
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
  const [week, setWeek] = useState(() => focusWeek())
  const [filter, setFilter] = useState<Filter>('todo')
  const [course, setCourse] = useState('')
  const [query, setQuery] = useState('')
  const [day, setDay] = useState<string | null>(null)
  const [allDates, setAllDates] = useState(false)
  const [install, setInstall] = useState<InstallPrompt | null>(null)
  const [calendarNow, setCalendarNow] = useState(() => appNow())
  const [clockStatus, setClockStatus] = useState<ClockStatus | null>(null)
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
        setClockStatus(null)
        client
          .clock?.()
          .then((status) => {
            if (!active) return
            setClockStatus(status)
            setWeek(focusWeek())
            setCalendarNow(appNow())
          })
          .catch(() => setClockStatus(null))
        setWeek(focusWeek())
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
    // background syncs (crawler, a teammate's sync) reach this tab within a minute
    if (!api || api.mode !== 'live') return
    const timer = setInterval(async () => {
      try {
        const [changes, tasks] = await Promise.all([api.changes(), api.tasks()])
        setWorkspace((current) => ({ ...current, changes, tasks }))
      } catch {
        /* the next full reload shows the error */
      }
    }, 60000)
    return () => clearInterval(timer)
  }, [api])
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
  const exportable = workspace.tasks.filter(
    (task) => ['proposed', 'confirmed'].includes(task.status) && task.deadline,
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
      api
        .clock?.()
        .then(setClockStatus)
        .catch(() => undefined)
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
    if (!api) return
    setPending(true)
    try {
      download(
        await api.calendar(),
        demo ? 'easyschool-demo-calendar.ics' : 'easyschool-calendar.ics',
      )
      setToast(
        `Calendar downloaded: ${exportable.length} open ${exportable.length === 1 ? 'task' : 'tasks'} with a deadline (done and dismissed are left out).`,
      )
    } catch (err) {
      setAlert(messageOf(err))
    } finally {
      setPending(false)
    }
  }
  const today = localDate(calendarNow)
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
      <Sidebar
        menu={menu}
        view={view}
        me={me}
        unseen={unseen.length}
        navigate={navigate}
        onClose={() => setMenu(false)}
      />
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
            {me ? (
              <>
                <span className="r-header-avatar" title={me.email}>
                  {me.email.slice(0, 2).toUpperCase()}
                </span>
                <button className="r-button r-small" onClick={onLogout}>
                  Log out
                </button>
              </>
            ) : (
              <span className="r-header-avatar" title="Jana · synthetic student persona">
                JK
              </span>
            )}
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
            <span />
            <div>
              <button
                className="r-button r-export"
                onClick={exportCalendar}
                disabled={busy || !exportable.length}
                title={
                  exportable.length
                    ? 'Download your open tasks with a deadline as an .ics calendar'
                    : 'No open task has a deadline yet'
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
                <WeekPage
                  board={{
                    week,
                    setWeek,
                    filter,
                    setFilter,
                    course,
                    setCourse,
                    query,
                    setQuery,
                    day,
                    setDay,
                    allDates,
                    setAllDates,
                  }}
                  workspace={workspace}
                  visibleTasks={visibleTasks}
                  weekActive={weekActive}
                  clockStatus={clockStatus}
                  calendarNow={calendarNow}
                  today={today}
                  demo={demo}
                  errors={errors}
                  syncResult={syncResult}
                  openTask={openTask}
                  navigate={navigate}
                />
              )}
              {view === 'changes' && (
                <ChangesView
                  changes={workspace.changes}
                  tasks={workspace.tasks}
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
              {view === 'sources' && me && <PortalsPanel onChanged={reloadWorkspace} />}
              {view === 'sources' && (
                <SourcesView
                  sources={workspace.sources}
                  demo={demo}
                  busy={busy}
                  canEdit={demo || !me || me.is_admin}
                  onAdd={(name, url) =>
                    sourceAction(() => api!.addSource({ type: 'course_page', name, url }))
                  }
                  onDelete={(id) => sourceAction(() => api!.deleteSource(id))}
                  onSync={(ids) => sync(ids)}
                />
              )}
              {view === 'courses' && me && (
                <SubscriptionsPanel key={loadKey} onSaved={reloadWorkspace} />
              )}
              {view === 'courses' && (
                <CoursesView
                  courses={workspace.courses}
                  tasks={workspace.tasks}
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
              {view === 'reminders' && me && <DiscordPanel />}
              {view === 'reminders' && me && <EmailPanel />}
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
