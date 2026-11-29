/** Account endpoints (log-in, courses, portals, Discord); the session is an HttpOnly cookie. */

export interface Me {
  id: number
  email: string
  is_admin: boolean
  courses: string[]
  portals_connected: boolean
}
export interface SubscriptionCourse {
  code: string
  name: string
  has_source: boolean
  subscribed: boolean
}

const base = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '')

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await fetch(base + path, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let message = `Request failed (${response.status}).`
    try {
      message = ((await response.json()) as { error?: string }).error || message
    } catch {
      /* keep the status message */
    }
    throw Object.assign(new Error(message), { status: response.status })
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}
