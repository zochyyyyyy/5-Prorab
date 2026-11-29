// "Today" is the backend's clock, not the browser's: the demo time machine (PUT /api/clock)
// moves it, and every week view must follow. The offset is learned from /api/health and syncs.
let offsetMs = 0

export function syncClock(serverNow: string | undefined | null) {
  const at = serverNow ? Date.parse(serverNow) : NaN
  if (Number.isFinite(at)) offsetMs = at - Date.now()
}

export function resetClock() {
  offsetMs = 0
}

export function appNow() {
  return new Date(Date.now() + offsetMs)
}
