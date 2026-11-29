# API contract v2 – frontend ⇄ backend

Product **EasySchool** (Challenge 5): one place for everything a TUKE student has to do for school.
Owner: integrator (Richard). Change only via Discord + integrator. Frontend codes against this file with
mock data until the backend is ready; the backend must return exactly these shapes.

- Base URL (dev): `http://localhost:8000/api` (the frontend proxies `/api`).
- JSON everywhere, UTF-8, field names `snake_case`.
- Datetimes: ISO 8601 **with offset**, Europe/Bratislava, e.g. `"2026-12-02T09:00:00+01:00"`. Dates: `"2026-12-02"`.
- IDs are strings. Lists are returned sorted as stated per endpoint.
- Errors: HTTP 4xx/5xx with `{ "error": "human readable message", "code": "machine_code" }`.
- **Accounts.** Every endpoint except `/api/health`, `GET /api/clock` and `/api/auth/*` needs a session:
  the HttpOnly cookie `easyschool_session` set by login/register (or `Authorization: Bearer <token>`).
  Without it: `401 unauthorized`. Admin-only (`403 forbidden` otherwise): `PUT/DELETE /api/clock`,
  `POST/DELETE /api/sources`. Tasks and changes are shared; each user sees only subscribed courses and
  has their own task status/edits, seen changes and reminder settings.
- The backend talks to the simulator (`simulator/README.md`) and to real course pages; the frontend never does.

## Shared objects

### Source (where a fact came from)
```json
{
  "id": "src_moodle",
  "type": "course_page | moodle | mais | mail | timetable",
  "name": "Moodle (SIMULATION)",
  "real": false,
  "url": "https://kurzy.kpi.fei.tuke.sk/...",
  "status": "ok | error | stale",
  "last_synced_at": "2026-11-29T18:00:00+01:00",
  "error": null
}
```

### Evidence (one source backing one task)
```json
{
  "source_id": "src_mail",
  "source_type": "mail",
  "url": "http://localhost:8100/mail/#msg-12",
  "title": "Posun termínu – Zadanie 2",
  "quote": "Zadanie 2 odovzdajte najneskôr vo štvrtok 3.12. do 23:59.",
  "quote_verified": true,
  "fetched_at": "2026-11-29T18:00:00+01:00"
}
```
`quote` is a verbatim substring of the source text; `quote_verified` is set by code, not by the model.

### Task (the core object)
```json
{
  "id": "tsk_7f3a",
  "course_code": "KP",
  "course_name": "Komponentové programovanie",
  "kind": "assignment | test | exam | exam_registration | project | other",
  "title": "Zadanie 2 – REST služba",
  "description": "Implementujte REST službu ...",
  "deadline": "2026-12-03T23:59:00+01:00",
  "deadline_raw": "do budúceho cvičenia",
  "deadline_resolved_by": "explicit | timetable | user | none",
  "deliverable": "ZIP so zdrojovým kódom",
  "submit_where": "Moodle",
  "points_max": 10,
  "status": "proposed | confirmed | dismissed | done",
  "submission_status": "submitted | not_submitted | unknown",
  "confidence": 0.92,
  "flags": ["new", "changed", "conflict", "uncertain"],
  "conflict": {
    "field": "deadline",
    "values": [
      { "value": "2026-12-04T23:59:00+01:00", "source_id": "src_moodle" },
      { "value": "2026-12-03T23:59:00+01:00", "source_id": "src_mail" }
    ]
  },
  "evidence": [ "<Evidence>", "..." ],
  "reminders": ["2026-11-30T18:00:00+01:00", "2026-12-02T18:00:00+01:00"],
  "updated_at": "2026-11-29T18:00:01+01:00"
}
```
- `flags` may be empty. `conflict` is `null` unless `"conflict"` is in `flags`.
- `confidence` < 0.6 ⇒ the backend adds `"uncertain"`; the UI shows "over / verify".
- `deadline` may be `null` when unknown (`deadline_resolved_by: "none"`, flag `uncertain`).

### Change (what moved since the last sync)
```json
{
  "id": "chg_19",
  "task_id": "tsk_7f3a",
  "course_code": "KP",
  "kind": "created | deadline_changed | updated | removed | conflict",
  "field": "deadline",
  "old_value": "2026-12-04T23:59:00+01:00",
  "new_value": "2026-12-03T23:59:00+01:00",
  "source_id": "src_mail",
  "detected_at": "2026-11-29T18:00:01+01:00",
  "seen": false
}
```

### Course
```json
{
  "code": "KP",
  "name": "Komponentové programovanie",
  "credits": 6,
  "url": "https://kurzy.kpi.fei.tuke.sk/...",
  "points_current": 14,
  "points_max_so_far": 20,
  "points_needed": 21,
  "points_max": 40,
  "pass_rules_text": "Zápočet: min. 21 z 40 bodov zo zadaní.",
  "pass_status": "on_track | at_risk | failed | passed | unknown",
  "points_still_needed": 7,
  "open_tasks": 2,
  "next_deadline": "2026-12-03T23:59:00+01:00",
  "exam_terms": [
    { "id": "ext_3", "date": "2027-01-12T09:00:00+01:00", "room": "PK6 C409",
      "capacity": 30, "registered": 28, "registration_open": true,
      "registration_closes": "2027-01-10T23:59:00+01:00", "is_registered": false }
  ]
}
```

### ReminderSettings
```json
{
  "rules": [
    { "kind": "assignment", "offsets_hours": [72, 24, 0], "at_time": "18:00", "day_of_at_time": "08:00" },
    { "kind": "test",       "offsets_hours": [168, 48, 24], "at_time": "18:00" },
    { "kind": "exam",       "offsets_hours": [336, 168, 48, 24], "at_time": "18:00" }
  ],
  "course_overrides": [ { "course_code": "KP", "kind": "assignment", "offsets_hours": [168, 24] } ],
  "instant": ["deadline_changed", "created", "conflict", "exam_registration"],
  "weekly_digest": { "enabled": true, "weekday": 6, "time": "18:00" },
  "quiet_hours": { "from": "22:00", "to": "07:00" },
  "channels": { "discord": true, "web_push": false }
}
```
`weekday`: 0 = Monday … 6 = Sunday. Defaults are exactly the values above.

## Endpoints

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/health` | – | `{ "status": "ok", "version": "0.2.0", "model": "deepseek-v4.1-flash", "simulator": "ok", "now": "2026-11-29T18:00:00+01:00" }` – `now` is the app's clock; the UI uses it as "today" |
| POST | `/api/auth/register` | `{ "email", "password" }` | `201` `Me` + session cookie; subscribed to every course with a source. `409 email_taken`, `403 signup_closed` |
| POST | `/api/auth/login` | `{ "email", "password" }` | `Me` + session cookie; `401 invalid_credentials` |
| POST | `/api/auth/logout` | – | `204` |
| GET | `/api/auth/me` | – | `Me` = `{ "id": 1, "email": "eva@tuke.sk", "is_admin": false, "courses": ["UX"], "portals_connected": false }` |
| PUT | `/api/portals` | – | `Me` with `portals_connected: true` – connects Moodle, MAIS and mail (SIMULATION: the demo student). Without it a user sees only public course pages: no portal tasks/evidence, `submission_status: "unknown"`, no points |
| DELETE | `/api/portals` | – | `Me` with `portals_connected: false` |
| GET | `/api/subscriptions` | – | `{ "courses": [{ "code": "UX", "name": "...", "has_source": true, "subscribed": true }] }` |
| PUT | `/api/subscriptions` | `{ "courses": ["UX", "KP"] }` | same as GET; `422 unknown_course` |
| GET | `/api/clock` | – | `{ "now", "real_now", "offset_seconds", "frozen", "current_week", "weeks" }` – `current_week` = calendar week of the semester, Mon–Sun |
| PUT | `/api/clock` | `{ "week": 6 }` or `{ "now": "2026-10-26T08:00:00+01:00" }` | clock status + `"simulator"` + `"sync"` (SyncResult) – demo time machine (`DEMO_MODE`), moves the backend and the simulator; time keeps running from there |
| DELETE | `/api/clock` | – | same as PUT – back to real time |
| GET | `/api/sources` | – | `{ "sources": [Source] }` |
| POST | `/api/sources` | `{ "type": "course_page", "name": "KP", "url": "https://..." }` | `201` `Source` |
| DELETE | `/api/sources/{id}` | – | `204` |
| POST | `/api/sync` | `{ "source_ids": ["src_moodle"] }` (optional; empty = all) | `SyncResult` (below) |
| GET | `/api/tasks` | query: `from`, `to` (dates), `status` (comma list), `course_code` | `{ "tasks": [Task] }` sorted by `deadline` asc, `null` last |
| GET | `/api/tasks/{id}` | – | `Task` |
| PATCH | `/api/tasks/{id}` | any of `{ "status", "deadline", "title", "submit_where" }` | `Task` (user edits set `deadline_resolved_by: "user"`) |
| POST | `/api/tasks/{id}/resolve-conflict` | `{ "source_id": "src_mail" }` | `Task` (conflict removed) |
| GET | `/api/changes` | query: `since` (datetime), `unseen` (bool) | `{ "changes": [Change] }` newest first |
| POST | `/api/changes/seen` | `{ "ids": ["chg_19"] }` | `204` |
| GET | `/api/courses` | – | `{ "courses": [Course] }` |
| GET | `/api/settings/reminders` | – | `ReminderSettings` |
| PUT | `/api/settings/reminders` | `ReminderSettings` | `ReminderSettings` |
| GET | `/api/notify/discord` | – | `{ "connected": false }` – the user's own Discord webhook |
| PUT | `/api/notify/discord` | `{ "webhook_url": "https://discord.com/api/webhooks/…" }` | `{ "connected": true }` – sends a welcome message first; `422 invalid_webhook`, `502 notify_failed`. After every sync each connected user gets one message with the changes in their courses |
| DELETE | `/api/notify/discord` | – | `{ "connected": false }` |
| GET | `/api/notify/email` | – | `{ "connected": false, "address": "eva@tuke.sk", "available": true }` – `available`: SMTP is set up and the account has an address |
| PUT | `/api/notify/email` | – | same – turns e-mail on after a welcome e-mail went out; `422 no_email`, `502 notify_failed` |
| DELETE | `/api/notify/email` | – | same, `connected: false` |
| POST | `/api/notify/example` | – | `{ "sent": true, "channels": ["discord", "email"], "text": "⏰ EasySchool reminder · in 2 days …" }` – a reminder for the user's next open deadline + the next 7 days, sent now to every connected channel (`sent: false` = preview only); `409 nothing_due`, `502 notify_failed` when every connected channel failed (error says why) |
| POST | `/api/notify/test` | `{ "channel": "discord" \| "email" }` | `{ "sent": true }` – to the user's webhook (or `DISCORD_WEBHOOK_URL`) |
| GET | `/api/calendar.ics` | query: `status=proposed,confirmed` (default: open tasks with a deadline), `token` (session token, for calendar apps) | `text/calendar` (webcal subscribable) |
| GET | `/api/receipt` | – | `Receipt` (below) |

### SyncResult
```json
{
  "started_at": "2026-11-29T18:00:00+01:00",
  "duration_ms": 8400,
  "sources": [ { "source_id": "src_moodle", "status": "ok", "items": 12, "error": null } ],
  "tasks_total": 23,
  "new": 4, "changed": 1, "conflicts": 1, "uncertain": 2
}
```
A failing source never fails the whole sync: it is reported with `status: "error"` and the rest continues.

### Receipt (Hassle Receipt for the demo)
```json
{
  "items": [
    { "label": "Manual check of all portals", "value": 23, "unit": "min", "kind": "measured" },
    { "label": "EasySchool sync + review",          "value": 1.5, "unit": "min", "kind": "measured" },
    { "label": "Sources checked automatically", "value": 9, "unit": "sources", "kind": "measured" },
    { "label": "Re-typing into calendar avoided", "value": 14, "unit": "entries", "kind": "simulated" }
  ]
}
```
`kind` is always one of `measured | estimated | simulated` and the UI shows it next to each number.

## Simulator

Simulated portals (Moodle Web Services-shaped API, MAIS, mailbox, timetable, admin panel for live
changes) run as a separate service on port 8100. Its API is documented in `simulator/README.md`.
Only the backend calls it.
