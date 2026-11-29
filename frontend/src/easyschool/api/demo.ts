import { createFixtures } from './fixtures.ts'
import {
  addDays,
  demoCalendar,
  fromLocalInput,
  localDate,
  sortTasks,
  focusWeek,
} from '../lib/domain.ts'
import type { EasySchoolApi, Task, Workspace } from './types.ts'

type Store = Pick<Storage, 'getItem' | 'setItem'>
export function resetDemoStorage() {
  try {
    window.localStorage.removeItem('easyschool-demo-v2-' + focusWeek())
  } catch {
    /* Reset still works for an in-memory demo. */
  }
}
export function createDemoApi(
  options: { now?: Date; storage?: Store | null; delay?: number } = {},
): EasySchoolApi {
  const now = options.now ?? new Date()
  const key = 'easyschool-demo-v2-' + focusWeek(now)
  let data: Workspace = createFixtures(now)
  let syncCount = 0
  let storage = options.storage
  if (storage === undefined) {
    try {
      storage = typeof window === 'undefined' ? null : window.localStorage
    } catch {
      storage = null
    }
  }
  try {
    const saved = storage?.getItem(key)
    if (saved) {
      const parsed = JSON.parse(saved) as { data: Workspace; syncCount: number }
      if (
        Array.isArray(parsed.data?.tasks) &&
        Array.isArray(parsed.data?.sources) &&
        parsed.data.settings
      ) {
        data = parsed.data
        syncCount = parsed.syncCount || 0
      }
    }
  } catch {
    /* A corrupted or unavailable demo store must not prevent opening the preview. */
  }
  const persist = () => {
    try {
      storage?.setItem(key, JSON.stringify({ data, syncCount }))
    } catch {
      /* In-memory demo still works. */
    }
  }
  const copy = <T>(value: T): T => structuredClone(value)
  const run = async <T>(action: () => T): Promise<T> => {
    if (options.delay !== 0)
      await new Promise((resolve) => setTimeout(resolve, options.delay ?? 180))
    const result = action()
    persist()
    return copy(result)
  }
  const find = (id: string): Task => {
    const task = data.tasks.find((t) => t.id === id)
    if (!task) throw new Error('Task not found.')
    return task
  }
  return {
    mode: 'demo',
    sources: () => run(() => data.sources),
    addSource: (source) =>
      run(() => {
        const created = {
          ...source,
          id: 'demo_source_' + crypto.randomUUID(),
          real: true,
          status: 'ok' as const,
          last_synced_at: null,
          error: null,
        }
        data.sources.push(created)
        return created
      }),
    deleteSource: (id) =>
      run(() => {
        data.sources = data.sources.filter((s) => s.id !== id)
      }),
    tasks: () => run(() => sortTasks(data.tasks)),
    task: (id) => run(() => find(id)),
    patchTask: (id, patch) =>
      run(() => {
        const task = find(id)
        if (
          patch.status === 'confirmed' &&
          (!('deadline' in patch ? patch.deadline : task.deadline) ||
            task.flags.includes('conflict'))
        )
          throw new Error('Resolve the deadline before confirming this task.')
        Object.assign(task, patch)
        if ('deadline' in patch) task.deadline_resolved_by = patch.deadline ? 'user' : 'none'
        task.updated_at = new Date().toISOString()
        return task
      }),
    resolveConflict: (id, sourceId) =>
      run(() => {
        const task = find(id)
        const selected = task.conflict?.values.find((value) => value.source_id === sourceId)
        if (!selected || task.conflict?.field !== 'deadline')
          throw new Error('Choose one of the conflicting deadline sources.')
        task.deadline = selected.value
        task.deadline_resolved_by = 'user'
        task.conflict = null
        task.flags = task.flags.filter((flag) => flag !== 'conflict')
        task.updated_at = new Date().toISOString()
        return task
      }),
    sync: (sourceIds) =>
      run(() => {
        const selected = sourceIds?.length
          ? data.sources.filter((s) => sourceIds.includes(s.id))
          : data.sources
        if (!selected.length) throw new Error('Add a source before syncing.')
        const started = new Date().toISOString()
        let changed = 0
        const reflection = data.tasks.find((task) => task.id === 'demo_ui')
        if (!syncCount && reflection && selected.some((source) => source.id === 'src_mail')) {
          const previous = reflection.deadline
          reflection.deadline = fromLocalInput(
            `${addDays(localDate(reflection.deadline!), -1)}T18:00`,
          )
          reflection.flags = [...new Set([...reflection.flags, 'changed' as const])]
          // Only the student confirms what goes on their plan: a moved deadline goes back to review.
          if (reflection.status === 'confirmed') reflection.status = 'proposed'
          reflection.updated_at = started
          reflection.evidence.push({
            source_id: 'src_mail',
            source_type: 'mail',
            url: 'http://localhost:8100/mail/',
            title: 'Updated reflection deadline (synthetic)',
            quote: `The reflection is now due on ${localDate(reflection.deadline!)} at 18:00.`,
            quote_verified: true,
            fetched_at: started,
          })
          data.changes.unshift({
            id: 'demo_sync_change',
            task_id: reflection.id,
            course_code: reflection.course_code,
            kind: 'deadline_changed',
            field: 'deadline',
            old_value: previous,
            new_value: reflection.deadline,
            source_id: 'src_mail',
            detected_at: started,
            seen: false,
          })
          syncCount++
          changed = 1
        }
        for (const source of selected) {
          source.last_synced_at = started
          if (source.id === 'src_timetable') {
            source.status = 'error'
            source.error =
              'Demo scenario: timetable refresh failed. Existing tasks are retained for review.'
          } else {
            source.status = 'ok'
            source.error = null
          }
        }
        return {
          started_at: started,
          duration_ms: 840,
          sources: selected.map((source) => ({
            source_id: source.id,
            status: source.status === 'error' ? ('error' as const) : ('ok' as const),
            items: data.tasks.filter((task) => task.evidence.some((e) => e.source_id === source.id))
              .length,
            error: source.error,
          })),
          tasks_total: data.tasks.length,
          new: 0,
          changed,
          conflicts: data.tasks.filter((task) => task.flags.includes('conflict')).length,
          uncertain: data.tasks.filter((task) => task.flags.includes('uncertain')).length,
        }
      }),
    changes: () => run(() => data.changes),
    markSeen: (ids) =>
      run(() => {
        data.changes = data.changes.map((change) =>
          ids.includes(change.id) ? { ...change, seen: true } : change,
        )
      }),
    courses: () =>
      run(() =>
        data.courses.map((course) => ({
          ...course,
          open_tasks: data.tasks.filter(
            (task) =>
              task.course_code === course.code && !['done', 'dismissed'].includes(task.status),
          ).length,
        })),
      ),
    reminders: () => run(() => data.settings!),
    saveReminders: (settings) =>
      run(() => {
        data.settings = copy(settings)
        return data.settings
      }),
    receipt: () =>
      run(() => {
        // Same rule as Export calendar: open tasks (proposed/confirmed) with a deadline.
        const entries = data.tasks.filter(
          (task) => ['proposed', 'confirmed'].includes(task.status) && task.deadline,
        ).length
        return {
          items: data.receipt!.items.map((item) =>
            item.label === 'Calendar entries without retyping' ? { ...item, value: entries } : item,
          ),
        }
      }),
    notify: () => run(() => ({ sent: true })),
    calendar: async () =>
      new Blob([demoCalendar(data.tasks)], { type: 'text/calendar;charset=utf-8' }),
  }
}
