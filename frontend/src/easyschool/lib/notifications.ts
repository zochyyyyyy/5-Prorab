import type { Change, Task } from '../api/types'
import { deadlineLabel } from './domain'

/** Browser notifications while EasySchool is open (Notification API, no server push). The
 * on/off choice and the changes already shown live in this browser only. */
const ENABLED_KEY = 'easyschool.notify'
const SHOWN_KEY = 'easyschool.notified'

const store = {
  get(key: string) {
    try {
      return localStorage.getItem(key)
    } catch {
      return null
    }
  },
  set(key: string, value: string) {
    try {
      localStorage.setItem(key, value)
    } catch {
      /* private mode: notifications still work for this page */
    }
  },
}

export type NotifyState = 'unsupported' | 'blocked' | 'off' | 'on'

export function notifyState(): NotifyState {
  if (typeof Notification === 'undefined') return 'unsupported'
  if (Notification.permission === 'denied') return 'blocked'
  return Notification.permission === 'granted' && store.get(ENABLED_KEY) === 'on' ? 'on' : 'off'
}

export async function enableNotifications(): Promise<NotifyState> {
  if (typeof Notification === 'undefined') return 'unsupported'
  const permission = await Notification.requestPermission()
  if (permission === 'granted') store.set(ENABLED_KEY, 'on')
  return notifyState()
}

export function disableNotifications(): NotifyState {
  store.set(ENABLED_KEY, 'off')
  return notifyState()
}

export function show(title: string, body: string) {
  if (notifyState() !== 'on') return
  const notification = new Notification(title, { body, icon: '/easyschool.svg', tag: title })
  notification.onclick = () => {
    window.focus()
    notification.close()
  }
}

const labels: Record<Change['kind'], string> = {
  created: 'New',
  deadline_changed: 'Deadline moved',
  updated: 'Updated',
  removed: 'Removed',
  conflict: 'Sources disagree',
}

function line(change: Change, tasks: Map<string, Task>) {
  const task = tasks.get(change.task_id)
  const what = `${labels[change.kind]} · ${change.course_code} ${task?.title ?? ''}`.trim()
  if (change.kind === 'deadline_changed')
    return `${what}: ${deadlineLabel(change.old_value)} → ${deadlineLabel(change.new_value)}`
  return what
}

/** One notification for the unread changes this browser has not shown yet. The first call
 * only remembers what is there, so opening the app never floods the screen. */
export function notifyNewChanges(changes: Change[], tasks: Task[]) {
  const unread = changes.filter((change) => !change.seen)
  const stored = store.get(SHOWN_KEY)
  const shown = new Set<string>(stored ? (JSON.parse(stored) as string[]) : [])
  const fresh = unread.filter((change) => !shown.has(change.id))
  store.set(SHOWN_KEY, JSON.stringify([...shown, ...fresh.map((change) => change.id)].slice(-500)))
  if (stored === null || !fresh.length) return
  const byId = new Map(tasks.map((task) => [task.id, task]))
  const body = fresh
    .slice(0, 3)
    .map((change) => line(change, byId))
    .join('\n')
  const more = fresh.length > 3 ? `\n…and ${fresh.length - 3} more` : ''
  show(
    fresh.length === 1 ? 'EasySchool: 1 change' : `EasySchool: ${fresh.length} changes`,
    body + more,
  )
}
