import { useEffect, useState } from 'react'
import { call, type SubscriptionCourse } from '../api/account'

/** Which courses the student follows; tasks and changes show only these. */
export function SubscriptionsPanel({ onSaved }: { onSaved(): void }) {
  const [courses, setCourses] = useState<SubscriptionCourse[] | null>(null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  useEffect(() => {
    call<{ courses: SubscriptionCourse[] }>('/subscriptions')
      .then((r) => setCourses(r.courses))
      .catch((err: Error) => setError(err.message))
  }, [])
  if (!courses) return error ? <p className="r-auth-error">{error}</p> : null
  const toggle = async (code: string) => {
    const chosen = courses
      .filter((c) => (c.code === code ? !c.subscribed : c.subscribed))
      .map((c) => c.code)
    setSaving(true)
    setError('')
    try {
      const r = await call<{ courses: SubscriptionCourse[] }>('/subscriptions', 'PUT', {
        courses: chosen,
      })
      setCourses(r.courses)
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }
  return (
    <section className="r-subscriptions" aria-label="My courses">
      <h2>My courses</h2>
      <p>Pick the courses you take. Your week, changes and reminders show only these.</p>
      <ul>
        {courses.map((c) => (
          <li key={c.code}>
            <label>
              <input
                type="checkbox"
                checked={c.subscribed}
                disabled={saving}
                onChange={() => toggle(c.code)}
              />
              <strong>{c.code}</strong> {c.name}
              {!c.has_source && <em> · no source yet</em>}
            </label>
          </li>
        ))}
      </ul>
      {error && <p className="r-auth-error">{error}</p>}
    </section>
  )
}
