import { syncClock } from '../lib/clock.ts'
import { createDemoApi } from './demo.ts'
import type {
  Change,
  ClockStatus,
  Course,
  Health,
  EasySchoolApi,
  Receipt,
  ReminderSettings,
  Source,
  SyncResult,
  Task,
} from './types.ts'

export class EasySchoolError extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, message: string, code = 'request_failed') {
    super(message)
    this.name = 'EasySchoolError'
    this.status = status
    this.code = code
  }
}
export function createLiveApi(base = '/api', fetcher: typeof fetch = fetch): EasySchoolApi {
  base = base.replace(/\/$/, '')
  const request = async <T>(
    path: string,
    method = 'GET',
    body?: unknown,
    timeout = 15000,
  ): Promise<T> => {
    let response: Response
    try {
      response = await fetcher(base + path, {
        method,
        headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(timeout),
      })
    } catch {
      throw new EasySchoolError(
        0,
        'The connection was interrupted. Refresh the workspace to check whether the change was saved before retrying.',
        'network_error',
      )
    }
    if (!response.ok) {
      let message = `The workspace returned an error (${response.status}). Please try again.`
      let code = 'request_failed'
      try {
        const error = (await response.json()) as { error?: string; code?: string }
        if (typeof error.error === 'string') message = error.error
        if (error.code) code = error.code
      } catch {
        /* Preserve the useful HTTP status for non-JSON responses. */
      }
      throw new EasySchoolError(response.status, message, code)
    }
    if (response.status === 204) return undefined as T
    try {
      return (await response.json()) as T
    } catch {
      throw new EasySchoolError(
        response.status,
        'The workspace returned an unreadable response. Please retry.',
        'invalid_response',
      )
    }
  }
  const invalid = () =>
    new EasySchoolError(
      200,
      'The workspace returned incomplete data. Refresh before making another change.',
      'invalid_response',
    )
  const task = (value: Task): Task => {
    if (
      !value ||
      typeof value.id !== 'string' ||
      typeof value.title !== 'string' ||
      (value.course_code != null && typeof value.course_code !== 'string') ||
      !['proposed', 'confirmed', 'dismissed', 'done'].includes(value.status) ||
      !Array.isArray(value.flags) ||
      !Array.isArray(value.evidence) ||
      typeof value.confidence !== 'number' ||
      !Number.isFinite(value.confidence) ||
      value.confidence < 0 ||
      value.confidence > 1 ||
      (value.deadline !== null &&
        (typeof value.deadline !== 'string' || !Number.isFinite(Date.parse(value.deadline))))
    )
      throw invalid()
    if (
      value.evidence.some(
        (e) =>
          !e ||
          typeof e.quote !== 'string' ||
          typeof e.quote_verified !== 'boolean' ||
          typeof e.url !== 'string',
      )
    )
      throw invalid()
    const flags = [...value.flags]
    const courseCode = value.course_code?.trim() || 'UNASSIGNED'
    const kinds = ['assignment', 'test', 'exam', 'exam_registration', 'project', 'other']
    const kind = kinds.includes(value.kind) ? value.kind : 'other'
    if (
      (courseCode === 'UNASSIGNED' ||
        kind !== value.kind ||
        value.confidence < 0.6 ||
        !value.evidence.length) &&
      !flags.includes('uncertain')
    )
      flags.push('uncertain')
    if (value.conflict) {
      if (
        !Array.isArray(value.conflict.values) ||
        value.conflict.values.some(
          (entry) =>
            !entry ||
            typeof entry.source_id !== 'string' ||
            typeof entry.value !== 'string' ||
            !Number.isFinite(Date.parse(entry.value)),
        )
      )
        throw invalid()
      if (!flags.includes('conflict')) flags.push('conflict')
    }
    return {
      ...value,
      course_code: courseCode,
      course_name: value.course_name || 'Course to verify',
      description: value.description || '',
      deadline_raw: value.deadline_raw || '',
      deliverable: value.deliverable || '',
      submit_where: value.submit_where || '',
      points_max: value.points_max ?? null,
      reminders: Array.isArray(value.reminders) ? value.reminders : [],
      kind,
      flags,
    }
  }
  const list = async <T>(path: string, key: string, check?: (item: T) => T): Promise<T[]> => {
    const result = await request<Record<string, T[]>>(path)
    if (!result || !Array.isArray(result[key])) throw invalid()
    return check ? result[key].map(check) : result[key]
  }
  return {
    mode: 'live',
    sources: () => list<Source>('/sources', 'sources'),
    addSource: (source) => request<Source>('/sources', 'POST', source),
    deleteSource: (id) => request<void>('/sources/' + encodeURIComponent(id), 'DELETE'),
    tasks: () => list<Task>('/tasks', 'tasks', task),
    task: async (id) => task(await request<Task>('/tasks/' + encodeURIComponent(id))),
    patchTask: async (id, patch) =>
      task(await request<Task>('/tasks/' + encodeURIComponent(id), 'PATCH', patch)),
    resolveConflict: async (id, sourceId) =>
      task(
        await request<Task>(`/tasks/${encodeURIComponent(id)}/resolve-conflict`, 'POST', {
          source_id: sourceId,
        }),
      ),
    sync: async (ids) => {
      const result = await request<SyncResult>(
        '/sync',
        'POST',
        ids?.length ? { source_ids: ids } : {},
        120000,
      )
      syncClock(result?.started_at)
      return result
    },
    changes: () => list<Change>('/changes', 'changes'),
    markSeen: (ids) => request<void>('/changes/seen', 'POST', { ids }),
    courses: () => list<Course>('/courses', 'courses'),
    reminders: () => request<ReminderSettings>('/settings/reminders'),
    saveReminders: (settings) => request<ReminderSettings>('/settings/reminders', 'PUT', settings),
    receipt: () => request<Receipt>('/receipt'),
    clock: async () => {
      const status = await request<ClockStatus>('/clock')
      syncClock(status?.now)
      return status
    },
    notify: () => request<{ sent: boolean }>('/notify/test', 'POST', { channel: 'discord' }),
    calendar: async () => {
      let response: Response
      try {
        response = await fetcher(base + '/calendar.ics?status=proposed,confirmed', {
          signal: AbortSignal.timeout(15000),
        })
      } catch {
        throw new Error('Calendar export is unavailable. Please retry.')
      }
      if (!response.ok || !(response.headers.get('content-type') ?? '').includes('text/calendar'))
        throw new Error('The calendar could not be exported. Please retry.')
      return response.blob()
    },
  }
}
export async function connectApi(
  options: { base?: string; forceDemo?: boolean; fetcher?: typeof fetch } = {},
): Promise<EasySchoolApi> {
  if (options.forceDemo) return createDemoApi()
  const base = (options.base ?? '/api').replace(/\/$/, '')
  const fetcher = options.fetcher ?? fetch
  let connectionNotice =
    'The backend is unreachable. This is the synthetic preview; connect again when the school API is running.'
  try {
    const response = await fetcher(base + '/health', { signal: AbortSignal.timeout(2500) })
    const health = (await response.json()) as Health
    const [major, minor] = (health.version || '').split('.').map(Number)
    if (response.ok && health.status === 'ok' && (major > 0 || (major === 0 && minor >= 2))) {
      syncClock(health.now)
      return createLiveApi(base, fetcher)
    }
    connectionNotice = response.ok
      ? `Backend ${health.version || 'version unknown'} is running, but school tasks require API 0.2.0 or newer. This is the synthetic preview.`
      : `The backend returned HTTP ${response.status}. This is the synthetic preview.`
  } catch {
    /* The clearly labelled preview remains usable before the team's API is ready. */
  }
  return { ...createDemoApi(), connectionNotice }
}
