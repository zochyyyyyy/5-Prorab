# Running EasySchool on your computer

EasySchool runs entirely on `localhost`: a Python backend (FastAPI) and a web frontend (React).
The backend reads the **real** UX course site (`kurzy.kpi.fei.tuke.sk/ux/`) and uses the PERUN AI
models to turn its pages into a list of things to submit.

## In short

```powershell
Copy-Item .env.example .env          # then put your PERUN_API_KEY into .env
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

Open **http://localhost:5173**, wait ~2 minutes for the first crawl, press **Sync all sources**.

---

## 1. What you need

| Tool | Version | Why |
|---|---|---|
| Python | 3.11 or newer | the backend |
| Node.js (includes npm) | 20 or newer (22.17+ to run frontend tests) | builds and serves the web UI |
| A PERUN API key | personal, from https://start.telit-hackathon2026.com | AI reads the course pages |

Alternative: **Docker Desktop** only (no Python or Node needed), see option A below.

## 2. One-time setup: the `.env` file

In the repository root:

```powershell
Copy-Item .env.example .env          # macOS/Linux: cp .env.example .env
```

Open `.env` and set at least:

```ini
PERUN_API_KEY=sk-...your key...
# optional but recommended: when your UX lab (cvičenie) starts, e.g. Wednesday 9:10
STUDENT_LABS=UX=st 09:10
```

`.env` is in `.gitignore`. Never commit it and never put the key into frontend code.

Optional, e-mail notifications (**Reminders → E-mail → Email me** sends to the account's address):

```ini
# Gmail: an app password (Google account -> Security -> App passwords), not your normal password
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=you@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_FROM=EasySchool <you@gmail.com>
```

Port 465 (or `SMTP_SSL=true`) uses TLS from the start, port 587 STARTTLS. To test without a real
mailbox, point it at a local catcher such as smtp4dev or MailHog: `SMTP_HOST=localhost`,
`SMTP_PORT=1025`, `SMTP_STARTTLS=false`.

Why `STUDENT_LABS`? The UX site writes deadlines as "Termín: pred začatím 6. cvičenia" (before
the 6th lab starts). With your lab time EasySchool computes the exact moment. Without it, the
deadline is set to the start of that week and the task is marked "verify". Days: `po ut st št
pi so ne` (or `mon` … `sun`); several courses: `UX=st 09:10, KP=po 11:00`.

## 3. Start it (pick one)

### Option A: Docker, one command

```powershell
docker compose up --build
```

| What | URL |
|---|---|
| Web app | http://localhost:8080 |
| Backend API | http://localhost:8000/api/health · docs: http://localhost:8000/docs |
| Simulator control panel (SIMULATION: Moodle, MAIS, mail, timetable) | http://localhost:8100/admin/ |

Data is kept in the Docker volume `easyschool-data` between restarts.

### Option B: Windows script

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

The script creates the Python environments, runs `npm install` the first time, and opens three
windows (simulator :8100, backend :8000, frontend :5173). Close the windows to stop.
macOS/Linux: `./run.sh` (Ctrl+C stops everything).

### Option C: by hand, two terminals

Terminal 1, backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

With [uv](https://docs.astral.sh/uv/) instead of pip (faster, same result):

```powershell
cd backend
uv venv
uv pip install -r requirements.txt
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
uvicorn app.main:app --port 8000
```

(Do not use `uv run` here: it would sync the environment to `pyproject.toml`, which lists no
dependencies, and uninstall them.)

Terminal 2, frontend:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The frontend forwards every `/api/...` request to the backend on
port 8000.

## 4. First use: what happens

0. Open the web app and **log in** as the admin from `.env` (`ADMIN_EMAIL` / `ADMIN_PASSWORD`,
   `admin` / `admin` in `.env.example`) or **sign up** with any email and password. A new account
   follows every course that has a source; change that under **Sources → My courses**. Each
   account has its own confirmed/done tasks, edits, seen changes and reminder settings.
1. On **Sources**, **Connect Moodle, MAIS & mail** (SIMULATION) adds the portals for your account:
   without it you see only public course pages; with it also points, pass rules and exam terms
   under **My courses**. Every **Sync** reads the simulated portals (simulator on port 8100): Moodle assignments
   and MAIS exam terms come with exact dates (no AI), mails go through the AI, and the timetable
   gives the lab times for "do budúceho cvičenia". A teacher's mail that moves a Moodle deadline
   shows as a **conflict**; work handed in on Moodle counts as done.
2. When the backend starts, it begins to **crawl the whole UX site in the background** (all labs,
   assignments and course rules; lectures are skipped). It is polite (10 seconds between
   requests, the crawl delay the faculty's `robots.txt` asks for), so the first crawl of the ~25
   pages takes about **4–5 minutes**. Later crawls only ask "has this page changed?".
2. When the crawl finishes, the backend builds the tasks by itself. You can also press **Sync all
   sources** at any time. It uses the pages crawled so far and asks the crawler for fresh ones.
3. Look at **My week**, **What changed** and **My courses**. Every task shows its deadline, where
   to submit, points, and the **exact sentences from the course pages** it was built from.
4. Tasks marked **Needs your review / verify** are ones the system is not sure about (for
   example, no lab time is set). Confirm or correct them; only confirmed tasks go to the calendar.
5. **Export calendar** downloads an `.ics` file. The same feed can be subscribed to at
   http://localhost:8000/api/calendar.ics.

### Time machine (for the demo)

Show the semester as it was in another week, for the backend and the simulator at once (admin
only, so log in first):

```powershell
Invoke-RestMethod -Method Post http://localhost:8000/api/auth/login -ContentType 'application/json' -Body '{"email": "admin", "password": "admin"}' -SessionVariable s
Invoke-RestMethod -Method Put http://localhost:8000/api/clock -WebSession $s -ContentType 'application/json' -Body '{"week": 6}'
Invoke-RestMethod http://localhost:8000/api/clock                                 # where are we now?
Invoke-RestMethod -Method Delete http://localhost:8000/api/clock -WebSession $s   # back to real time
```

Or in http://localhost:8000/docs: `POST /api/auth/login` first (the cookie stays), then
`PUT /api/clock`. Labs of later weeks count as not
published yet; moving forward makes them appear as new tasks. Reload the web app after a jump.

## 5. Check that it works

| Check | Expected |
|---|---|
| http://localhost:8000/api/health | `{"status":"ok","version":"0.2.0",...}` |
| http://localhost:8000/api/sources | the UX source with `"status":"ok"` after the first crawl |
| top right of the web app | **Live workspace** (not a demo/preview banner) |

Crawl by hand and list the pages it kept:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.scrapers.course_site
```

Run the backend checks (same as CI): `ruff check . ; ruff format --check . ; python -m pytest -q`

## 6. Troubleshooting

| You see | Meaning and fix |
|---|---|
| The web app shows a demo/preview banner | The backend is not running or not reachable on :8000. Start it, then click **Connect live workspace**. |
| Sync result: `ai_unavailable: PERUN_API_KEY is not set` | Put your key into `.env` in the repository root and restart the backend. |
| Sync result: `no pages crawled yet` | The first crawl is still running (about 2 minutes). Wait and sync again. |
| Source status `stale` | A page could not be fetched or read this time; the previous version is used. |
| Every UX deadline is Monday 00:00 and marked "verify" | Set `STUDENT_LABS` in `.env` (step 2) and restart. |
| E-mail: `the SMTP server refused the login` | Wrong `SMTP_USER` / `SMTP_PASSWORD`; Gmail needs an app password (2-step verification on). |
| E-mail: "not set up on this server yet" | `SMTP_HOST` is empty in `.env` (step 2); restart the backend after setting it. |
| `address already in use` / port busy | Something else uses 8000/5173/8080. Stop it, or run the backend with `--port 8001` (then the frontend proxy in `frontend/vite.config.ts` must point there too). |
| Start from scratch | Stop the backend and delete `backend/data/` (Docker: `docker compose down -v`). |

## 7. What this version does (MVP) and what comes next

| Works now | Comes next |
|---|---|
| Real UX course site: crawl, AI link choice, AI extraction with verified quotes | More real course sites (KP, DBS: `COURSES=UX,KP,DBS`) |
| Deadlines from the semester calendar and your lab time | Reminders at their scheduled time (after each sync the changes go to Discord / e-mail; **Send an example reminder** shows one now) |
| Moodle, MAIS, school mail and timetable from the simulator (SIMULATION, after **Connect Moodle, MAIS & mail**) | Weekly digest |
| One task per submission even if several pages and portals mention it; conflicts shown with both quotes | Real Moodle (needs only a URL + token) |
| Change history between syncs, your own edits kept | |
| Calendar export, course overview, Hassle Receipt numbers | |

## FAQ

**Why do we need npm if the backend is Python?**
The web UI is a React + TypeScript app. Browsers only run JavaScript, so the TypeScript/JSX code
has to be compiled first. That is what Node.js and npm do (`npm ci` installs the build tools,
`npm run dev` compiles and serves the UI). Python is not involved in the frontend at all. If you
want to avoid Node on your machine, use Docker (option A): Node then runs only inside the build
container.

**Can I use uv instead of pip?**
Yes, for the backend. `uv venv` + `uv pip install -r requirements.txt` gives the same environment,
faster. The team standard stays `requirements.txt` + pip because Docker, `run.ps1` and CI use it.

**Is any personal data sent anywhere?**
Only the text of the public UX pages goes to the PERUN model. Your key stays in `.env` on your
computer. There are no logins to school systems.
