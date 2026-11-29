import { useState } from 'react'
import {
  disableNotifications,
  enableNotifications,
  notifyState,
  show,
  type NotifyState,
} from '../lib/notifications'

const hints: Record<NotifyState, string> = {
  unsupported: 'This browser cannot show notifications.',
  blocked: 'Blocked for this site: allow notifications in the browser’s site settings.',
  off: 'Get a notification here when a sync finds something new, while EasySchool is open.',
  on: 'On in this browser: new and moved deadlines pop up after each sync.',
}

export function BrowserNotifications() {
  const [state, setState] = useState<NotifyState>(() => notifyState())
  return (
    <div className="r-toggle-line r-browser-notify">
      <span>
        <strong>Browser notifications</strong>
        <small>{hints[state]}</small>
      </span>
      {state === 'off' && (
        <button
          type="button"
          className="r-button r-small r-primary"
          onClick={async () => setState(await enableNotifications())}
        >
          Turn on
        </button>
      )}
      {state === 'on' && (
        <span className="r-button-row">
          <button
            type="button"
            className="r-button r-small"
            onClick={() =>
              show('EasySchool: 1 change', 'Deadline moved · UX Zadanie – časť 2: Wed → Fri 23:59')
            }
          >
            Show an example
          </button>
          <button
            type="button"
            className="r-button r-small"
            onClick={() => setState(disableNotifications())}
          >
            Turn off
          </button>
        </span>
      )}
    </div>
  )
}
