# Backend (FastAPI)

Reads the student's **real** public course site (MVP: UX, `kurzy.kpi.fei.tuke.sk/ux/`), lets the AI
pick the relevant pages and extract every submission with a verbatim quote, turns "Termín: pred
začatím 6. cvičenia" into a date from the semester calendar, merges what several pages say about
the same submission and serves it all as [`../CONTRACT.md`](../CONTRACT.md) v2.
Swagger UI: http://localhost:8000/docs

## Setup and run

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Copy `../.env.example` to `../.env` (repo root) and put your personal `PERUN_API_KEY` there.
Without a key everything runs, but pages cannot be turned into tasks (the source reports
`ai_unavailable`) and link selection falls back to the keyword filter.

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `backend/data/app.db` | `sqlite:///path` (compose uses `/data/easyschool.db`) |
| `COURSES` | `UX` | Course codes from `config/school-tuke-fei.json` whose page is crawled |
| `STUDENT_LABS` | – | Your lab times, e.g. `UX=st 09:10`, so "pred začatím N. cvičenia" is exact |
| `CRAWL_ENABLED` | `true` | Background crawl at start and every `CRAWL_INTERVAL_S` (21600) |
| `AI_NAVIGATION` | `true` | AI chooses which links to follow (keyword safety net always on) |
| `EXTRA_COURSE_HOSTS` | – | More hosts allowed for `POST /api/sources` (https only) |
| `DISCORD_WEBHOOK_URL` | – | Enables `POST /api/notify/test` |
| `APP_NOW` | – | Freeze "now" (ISO datetime) for demos and tests |

Crawl once by hand and see which pages were kept: `python -m app.sources.course_site`.

## How a sync works

```
background crawler (10 s between requests, 304 for unchanged pages)
  start page -> links with menu section + teaching week -> AI navigator (+ keyword safety net)
  -> pages stored in SQLite
POST /api/sync
  pages whose text changed -> app.ai.extract (Tomáš) -> items with quotes
  -> domain.deadlines: week / "pred začatím N. cvičenia" / "do konca N. týždňa" -> datetime
  -> domain.matching: same submission across pages ("2. odovzdávka", "časť 2", "druhej")
  -> domain.merge: one task, all quotes as evidence, conflict if precise statements disagree
  -> domain.diff: created / deadline_changed / updated / removed -> /api/changes
```

- A sync never waits for the crawler; when the crawler finds a changed page it syncs by itself.
- A failing page, site or AI keeps the previous results. Tasks disappear only after their
  sources stopped listing them in two healthy syncs.
- The student's own decisions (status, own deadline, resolved conflict, title) survive syncs.
- Confidence < 0.6 or an unverified quote -> `uncertain`, shown as "verify" in the UI.

## Layout

| Path | What |
|---|---|
| `app/main.py` | app factory, startup (DB, course sources, background crawler) |
| `app/config.py`, `app/clock.py` | settings from env + school profile; "now" in Europe/Bratislava |
| `app/api/` | REST endpoints, `schemas.py` = CONTRACT.md models, `errors.py` = `{error, code}` |
| `app/domain/` | pure logic: semester, deadlines, matching, merge, diff, reminders, courses |
| `app/sources/course_site/` | fetcher, HTML parsing, scope (allow-list), navigation, crawler |
| `app/sync/` | sync pipeline, background crawl scheduler |
| `app/store/` | SQLite schema and data access |
| `app/exports/` | `calendar.ics`, Hassle Receipt |
| `app/notify/` | Discord webhook |
| `app/ai/` | AI module (Tomáš): `extract`, quotes, cache, eval; `navigate.py` link choice |
| `tests/` | API, crawler, deadlines, pipeline tests on saved real UX pages (`fixtures/ux/`) |

## Checks (same as CI)

```powershell
ruff check . ; ruff format --check . ; python -m pytest -q
```

Tests never touch the network or the model: the UX site is served from `tests/fixtures/ux` and
the extractor is a fake with the same output shape.

## Security notes

The server fetches pages itself, so a course source must be an `https://` URL on an allowed
course host (no IP addresses, no custom ports); the crawler stays on the same host and under
the start page's directory, checks every redirect, and stops reading a page at 2 MB.
The model only picks links by id from the list it is given. There is no login (one persona).
