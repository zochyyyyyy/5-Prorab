import { createDemoApi } from './demo.ts'
import type {
  Change,
  Course,
  Health,
  RadarApi,
  Receipt,
  ReminderSettings,
  Source,
  SyncResult,
  Task,
} from './types.ts'

export class RadarError extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, message: string, code = 'request_failed') {
    super(message)
    this.name = 'RadarError'
    this.status = status
    this.code = code
  }
}
export function createLiveApi(base = '/api', fetcher: typeof fetch = fetch): RadarApi {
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
      throw new RadarError(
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
      throw new RadarError(response.status, message, code)
    }
    if (response.status === 204) return undefined as T
    try {
      return (await response.json()) as T
    } catch {
      throw new RadarError(
        response.status,
        'The workspace returned an unreadable response. Please retry.',
        'invalid_response',
      )
    }
  }
  const invalid = () =>
    new RadarError(
      200,
      'The workspace returned incomplete data. Refresh before making another change.',
      'invalid_response',
    )
  const task = (value: Task): Task => {
    if (
      !value ||
      typeof value.id !== 'string' ||
      typeof value.title !== 'string' ||
      typeof value.course_code !== 'string' ||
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
    return value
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
    sync: (ids) =>
      request<SyncResult>('/sync', 'POST', ids?.length ? { source_ids: ids } : {}, 120000),
    changes: () => list<Change>('/changes', 'changes'),
    markSeen: (ids) => request<void>('/changes/seen', 'POST', { ids }),
    courses: () => list<Course>('/courses', 'courses'),
    reminders: () => request<ReminderSettings>('/settings/reminders'),
    saveReminders: (settings) => request<ReminderSettings>('/settings/reminders', 'PUT', settings),
    receipt: () => request<Receipt>('/receipt'),
    notify: () => request<{ sent: boolean }>('/notify/test', 'POST', { channel: 'discord' }),
    calendar: async () => {
      let response: Response
      try {
        response = await fetcher(base + '/calendar.ics?status=confirmed', {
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
): Promise<RadarApi> {
  if (options.forceDemo) return createDemoApi()
  const base = (options.base ?? '/api').replace(/\/$/, '')
  const fetcher = options.fetcher ?? fetch
  try {
    const response = await fetcher(base + '/health', { signal: AbortSignal.timeout(2500) })
    const health = (await response.json()) as Health
    const [major, minor] = (health.version || '').split('.').map(Number)
    if (response.ok && health.status === 'ok' && (major > 0 || (major === 0 && minor >= 2)))
      return createLiveApi(base, fetcher)
  } catch {
    /* The clearly labelled preview remains usable before the team's API is ready. */
  }
  return createDemoApi()
}
