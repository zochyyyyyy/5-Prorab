// Typed API client for CONTRACT.md. Falls back to mock data when the backend is unreachable
// or when VITE_USE_MOCK=true.
import * as mock from './mock'
import type {
  AnalyzeRequest,
  AnalyzeResponse,
  ApiErrorBody,
  ChatRequest,
  ChatResponse,
  DocumentsResponse,
  HealthResponse,
} from './types'

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? '/api'
const FORCE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

export type ApiMode = 'live' | 'mock'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// ---- mode detection -------------------------------------------------------

let modePromise: Promise<ApiMode> | null = null
const listeners = new Set<(mode: ApiMode) => void>()

async function detectMode(): Promise<ApiMode> {
  if (FORCE_MOCK) return 'mock'
  try {
    const res = await fetch(`${BASE}/health`, { signal: AbortSignal.timeout(2500) })
    const isJson = (res.headers.get('content-type') ?? '').includes('application/json')
    return res.ok && isJson ? 'live' : 'mock'
  } catch {
    return 'mock'
  }
}

export function getApiMode(): Promise<ApiMode> {
  if (!modePromise) {
    modePromise = detectMode().then((mode) => {
      listeners.forEach((cb) => cb(mode))
      return mode
    })
  }
  return modePromise
}

/** Re-check whether the backend is reachable (e.g. after starting it). */
export function recheckApiMode(): Promise<ApiMode> {
  modePromise = null
  return getApiMode()
}

export function onApiModeChange(cb: (mode: ApiMode) => void): () => void {
  listeners.add(cb)
  return () => listeners.delete(cb)
}

function switchToMock() {
  modePromise = Promise.resolve('mock')
  listeners.forEach((cb) => cb('mock'))
}

// ---- request helpers ------------------------------------------------------

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init)
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`
    try {
      const body = (await res.json()) as Partial<ApiErrorBody>
      if (body.error) message = body.error
    } catch {
      // non-JSON error body
    }
    throw new ApiError(res.status, message)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

/** Runs the live call; on a network failure (backend down) switches to mock mode. */
async function call<T>(live: () => Promise<T>, fallback: () => Promise<T>): Promise<T> {
  if ((await getApiMode()) === 'mock') return fallback()
  try {
    return await live()
  } catch (err) {
    const networkError = err instanceof TypeError
    const proxyDown = err instanceof ApiError && [502, 503, 504].includes(err.status)
    if (networkError || proxyDown) {
      switchToMock()
      return fallback()
    }
    throw err
  }
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

// ---- endpoints (CONTRACT.md) ----------------------------------------------

/** GET /api/health */
export function getHealth(): Promise<HealthResponse> {
  return call(() => request<HealthResponse>('/health'), mock.health)
}

/** POST /api/documents (multipart, field `files`) */
export function uploadDocuments(files: File[]): Promise<DocumentsResponse> {
  return call(
    () => {
      const form = new FormData()
      files.forEach((file) => form.append('files', file))
      return request<DocumentsResponse>('/documents', { method: 'POST', body: form })
    },
    () => mock.uploadDocuments(files),
  )
}

/** GET /api/documents */
export function listDocuments(): Promise<DocumentsResponse> {
  return call(() => request<DocumentsResponse>('/documents'), mock.listDocuments)
}

/** DELETE /api/documents/{id} */
export function deleteDocument(id: string): Promise<void> {
  return call(
    () => request<void>(`/documents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    () => mock.deleteDocument(id),
  )
}

/** POST /api/analyze */
export function analyze(req: AnalyzeRequest): Promise<AnalyzeResponse> {
  return call(
    () => request<AnalyzeResponse>('/analyze', json(req)),
    () => mock.analyze(req),
  )
}

/** POST /api/chat */
export function chat(req: ChatRequest): Promise<ChatResponse> {
  return call(
    () => request<ChatResponse>('/chat', json(req)),
    () => mock.chat(req),
  )
}

export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message
  return String(err)
}
