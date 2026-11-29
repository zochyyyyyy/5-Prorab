# EasySchool – everything you have to do for school, in one place

**Team Prorab · DT IT Hackathon 2026 · Challenge 5 "Make It Disappear"**

**The hassle:** every Sunday evening a TUKE student opens course web pages, Moodle, MAIS, the school
mailbox and Teams to find out *what do I have to submit this week?* Deadlines are scattered, written as
"week 6" or "by the next lab", and teachers move them by e-mail.

**EasySchool makes it disappear:** one click on **Sync** reads all sources and returns a verified plan for the
week – task, deadline, where to submit, the **source with a verbatim quote**, and a **confidence** score.
Uncertain items and conflicts between sources are flagged for the student to decide. Confirmed tasks go
to the calendar, and reminders arrive in time (and immediately when a deadline changes).

- One person: Jana, 3rd-year Bachelor student of Informatics at FEI TUKE (fictional persona).
- One trigger: Sunday evening review / a deadline change.
- One task: find out what to submit, by when and where.

## Quick start

Step-by-step guide with troubleshooting: **[docs/running-locally.md](docs/running-locally.md)**.

**Docker (one command):**
```bash
cp .env.example .env        # put your own PERUN_API_KEY into .env
docker compose up --build
```
| What | URL |
|---|---|
| EasySchool web app | http://localhost:8080 |
| Backend API | http://localhost:8000/api/health |
| Simulator control panel (SIMULATION) | http://localhost:8100/admin/ |

**Without Docker:** `powershell -ExecutionPolicy Bypass -File .\run.ps1` (Windows) or `./run.sh`
(macOS/Linux). The app then runs at http://localhost:5173.

Check the whole running stack before a demo: `python scripts/e2e_check.py` (add `--live-change` to
rehearse the live deadline change). For the pitch use the demo preset at the end of `.env.example`.

Requirements: Python 3.11+, Node.js 22+, or Docker Desktop. LLM calls go to the PERUN supercomputer
(OpenAI-compatible API, key from the hackathon portal).

**Status of this version (MVP):** the backend reads the real UX course site and builds tasks from it
with AI. After **Connect Moodle, MAIS & mail**, every sync also reads Moodle, MAIS, mail and the
timetable from the simulator (SIMULATION) and merges them with the course page. Details: the
"What this version does" table in the guide above.

## What is real and what is simulated

Judges asked us to be explicit, so here it is:

| Part | Status | Notes |
|---|---|---|
| Public course pages (kurzy.kpi.fei.tuke.sk) | **REAL** | fetched live and politely, cached as a fallback for the demo |
| AI extraction (PERUN models) | **REAL** | quotes are verified against the source text by code |
| Deadline resolution, merging, conflicts, reminders, calendar | **REAL** (our own logic) | being built in `backend/` during the hackathon – see the status table below |
| Moodle | **SIMULATED** | `simulator/` exposes a Moodle Web Services-shaped API; a real Moodle needs only a URL + token |
| MAIS (study system, exam terms, grades) | **SIMULATED** | MAIS has no public API and is behind login |
| School mailbox / Teams notifications | **SIMULATED** | synthetic messages – no real personal data |
| Timetable | **SIMULATED** | iCal feed of the persona's week |
| Student persona and all simulated people | **SYNTHETIC** | fictional student, teachers and mails (`@tuke-sim.sk`) |

Real course pages are public web pages and can mention real staff; we use them only to find
deadlines and never store or show contact details. Everything simulated carries a visible
**SIMULATION** badge.

## Status (updated during the hackathon)

| Part | State |
|---|---|
| Simulator (Moodle, MAIS, mail, timetable, admin panel) | done, 75 tests |
| AI extraction, quote verification, week-number deadlines, course pages | done, tests in `backend/app/ai/tests` |
| Frontend (all CONTRACT v2 screens, demo data fallback) | done, tests in `frontend/tests` |
| Backend engine implementing CONTRACT v2 (`/api/sync`, `/api/tasks`, …) | done for the real UX course site: crawler with AI link choice, extraction, deadlines from the semester calendar, cross-page merge, change history, calendar; tests in `backend/tests` |
| End-to-end flow real course page → backend → frontend | done (needs a PERUN key in `.env`) |
| Simulator connectors (Moodle, MAIS, mail, timetable) → backend | done: Sync reads the simulated portals once the student connects them; Moodle vs. mail deadline conflicts shown with both quotes (mail extraction needs the PERUN key) |

The frontend shows built-in demo data until the backend reports API version 0.2. The simulator control panel lets us change
a deadline live during the demo to show how EasySchool reacts.

## Architecture

```
            ┌──────────────── simulator (:8100) ─────────────────┐
            │ Moodle-sim · MAIS-sim · mailbox · timetable · admin │
            └───────────────▲────────────────────────────────────┘
                            │ HTTP
frontend (React PWA) ──/api──► backend (FastAPI) ──► PERUN LLM (extraction)
                            │
                            └──► real public course pages (kurzy.kpi.fei.tuke.sk)
```

Sync pipeline: connectors → snapshots + diff (SQLite) → deterministic mapping for API sources → LLM
extraction only for unstructured text → quote verification → deadline resolution (week numbers and
"by the next lab" via the timetable) → merge duplicates → conflict detection → confidence → human
confirmation → calendar feed and reminders.

## Repository layout

| Folder | What | Owner |
|---|---|---|
| `frontend/` | React + Vite + TypeScript + Tailwind, installable PWA | Dmytro |
| `backend/` | FastAPI engine: connectors, sync, merge, reminders, calendar | Vlad |
| `backend/app/ai/` | PERUN extraction, quote verification, confidence, evaluation | Tomáš |
| `simulator/` | simulated Moodle, MAIS, mailbox, timetable + admin panel | Richard |
| `docker/`, `docker-compose.yml`, `run.ps1`, CI | one-command run, CI | Richard |

API between frontend and backend: [CONTRACT.md](CONTRACT.md). Team rules for humans and AI assistants:
[AGENTS.md](AGENTS.md).

## Team

Richard Palocsányi (project lead, simulator, integration) · Vladyslav Teteruk (senior developer lead,
backend) · Dmytro Didichenko (frontend) · Tomáš Miženko (AI)

## Prompt for your AI assistant (team members)

Paste this at the start of every new chat with Claude / Copilot Chat / ChatGPT / OpenCode:

```text
I'm on team "Prorab" at DT IT Hackathon 2026 (Kosice, 28-29 Nov, submission Sun 12:00).
Repo: https://github.com/zochyyyyyy/5-Prorab
We build "EasySchool": one place for everything a TUKE student must do for school (real course pages +
simulated Moodle/MAIS/mail/timetable, weekly plan with sources, confidence, reminders, calendar).
My role: <FRONTEND (Dmytro) | BACKEND (Vlad) | AI (Tomas) | LEAD (Richard)>
1. git pull, then read AGENTS.md, CONTRACT.md, README.md and simulator/README.md. Follow AGENTS.md strictly.
2. Edit only files in my role's folder. Shared files (CONTRACT.md, root configs) only via the lead.
3. Own branch per task, small English Conventional Commits, PR to main, git pull --rebase often.
4. Never commit .env or API keys. Never add AI attribution to commits.
5. CONTRACT.md is the API between frontend and backend - code against it, don't invent endpoints.
6. After every finished task, give me a 2-line status for our Discord.
Confirm you understood, then tell me the first steps for my role.
```

## Links

- Devpost: https://dtit-hackathon-2026.devpost.com
- Hackathon info: https://hackathon.deutschetelekomitsolutions.sk/join
- PERUN AI portal: https://start.telit-hackathon2026.com
