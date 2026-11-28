# Backend (FastAPI)

Reads the student's **real** public course site (MVP: UX, `kurzy.kpi.fei.tuke.sk/ux/`), lets the AI
extract every submission from its pages with a verbatim quote, turns "Termín: pred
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
`ai_unavailable`).

**Settings:** every variable, its default and its meaning is listed in
[`../.env.example`](../.env.example). The code reads them in exactly one place,
`app/core/config.py` (`Settings`); fixed values that are not per-environment live in
`app/core/constants.py`.

Crawl once by hand and see which pages were kept: `python -m app.scrapers.course_site`.

## How a sync works

```
background crawler (10 s between requests, 304 for unchanged pages)
  the whole course site except lectures, obligation pages first
  -> each page stored with its text, links, menu section and teaching week
POST /api/sync (and after every crawl, and after the time machine moves)
  lab pages of weeks after "now" are not published yet -> skipped
  pages whose text changed -> app.ai.extract (Tomáš) -> items with quotes
  -> only actionable items: a date or rule for one, points, or an exam/test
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
- "do budúceho cvičenia" counts from the week of the page it is on (lab 7 -> lab 8).

## Time machine (demo)

One clock for everything: `app/core/clock.py` = real time + an offset. `PUT /api/clock
{"week": 6}` (or `{"now": "…"}`) moves the backend **and** the simulator to Monday 08:00 of
that week, and time keeps running from there; `DELETE /api/clock` goes back to real time.
The UI takes "today" from `/api/health.now`. Going forward is a normal sync (newly published
labs show up as new); going back rebuilds the task list. Only with `DEMO_MODE=true`.

## Layout

```
app/
├── main.py           creates the app: routes, startup (DB, course sources, background crawler)
├── core/             shared, no business logic: config.py (Settings), constants.py, clock.py, errors.py
├── api/              HTTP only: routes/ (one file per resource), schemas/ (CONTRACT.md models), deps.py
├── domain/           pure logic, no I/O: semester, deadlines, matching, merge, diff, reminders, courses
├── scrapers/         where data comes from
│   ├── web/          shared for every site: fetcher (polite HTTP), html (text + links), scope (security)
│   └── course_site/  crawl one course site, navigation (AI + keyword safety net)
├── ai/               everything that calls the model (Tomáš): extract, navigate, pass_rules, prompts
│   └── tools/        manual tools, not used at runtime: eval, try_extract, warmup
├── services/         orchestration: sync.py (pipeline), scheduler.py (background crawl), tasks.py (API view)
├── storage/          schema.sql, db.py, repositories/ (one file per table, SQL only)
├── notifications/    channels/discord.py
└── exports/          calendar.py (.ics), receipt.py (Hassle Receipt)
tests/                mirrors app/: api/, domain/, scrapers/, services/, fixtures/ux (saved real pages)
```

Rule of thumb: `api` calls `services`, `services` use `domain` + `scrapers` + `storage`;
`domain` imports nothing from the others, so it is tested without mocks.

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
