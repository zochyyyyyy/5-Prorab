# Pitch, Devpost text and Hassle Receipt

Owner: Richard. Numbers marked `X` are filled in after we measure them (never invent numbers).

## 1. Devpost

**Project name:** `5 - Prorab` (format `<challenge_number> - <team_name>`, confirmed by organizers on Slack)

**Tagline:** EasySchool – everything a TUKE student has to submit this week, in one place, with sources.

**Inspiration**
Every Sunday evening we open course pages, Moodle, MAIS, the school mailbox and Teams just to answer one
question: *what do I have to submit this week?* Deadlines are written as "week 6" or "by the next lab",
and teachers move them by e-mail. Missing one costs points.

**What it does**
EasySchool reads all of a student's sources with one click and returns a verified plan for the week: task,
deadline, where to submit, the source with a verbatim quote and a confidence score. Week numbers and
"by the next lab" are resolved from the timetable. When two sources disagree, EasySchool shows both quotes
and lets the student decide. Confirmed tasks go to the calendar; reminders arrive in time and
immediately when a deadline changes. "Will I pass?" shows how many points are still needed per course.

**How we built it**
React + TypeScript PWA, FastAPI backend with pluggable connectors, SQLite snapshots and diffs, LLM
extraction on the PERUN supercomputer (deepseek-v4.1-flash) only for unstructured text, with every quote
verified against the source by code. Moodle, MAIS, the mailbox and the timetable are simulated by our own
service (Moodle Web Services-shaped API) because they are behind login; public course pages are real.

**Challenges** – deadlines written as week numbers and relative phrases; making the model never invent a
date (quote verification + confidence); conflicting sources; building a believable simulation fast.

**Accomplishments** – one complete working flow from real pages and simulated portals to a calendar;
measured time saving (Hassle Receipt); live demo of a teacher moving a deadline.

**What we learned** – (fill in Sunday morning)

**What's next** – connect a real Moodle with a student token; browser extension that reads MAIS and
Teams while the student is logged in (no stored passwords); other Slovak universities via new
connectors; the same engine for employees (mandatory trainings, approvals, HR deadlines).

**Built with:** react, typescript, vite, tailwindcss, python, fastapi, sqlite, docker, perun, llm,
openai-api, pwa

**Links:** https://github.com/zochyyyyyy/5-Prorab · demo video (YouTube unlisted, Sunday)

## 2. Hassle Receipt – measured live on stage

We do not put invented "minutes saved" on a slide. Instead we time the manual way LIVE:

1. A stopwatch is visible on screen (phone stopwatch held to the camera, or a browser stopwatch tab).
2. Teammate A starts it and does the manual search for ONE course: open the public course page,
   find the assignment ("pred začatím 6. cvičenia" / "6. týždeň"), look up which semester week it is
   today, switch to Moodle to check the submission. Stop after ~20 s: "…and that is one course of five."
3. Teammate B clicks **Sync** in EasySchool. The app shows its own sync time (`duration_ms` from
   `/api/sync`) and the whole week appears with sources and quotes.

Numbers we may say out loud, and how we label them:

| Number | Kind | Where it comes from |
|---|---|---|
| seconds of the manual search shown on the stopwatch | measured (live) | stopwatch on stage |
| EasySchool sync time | measured (live) | `SyncResult.duration_ms` |
| sources checked, tasks found, conflicts, uncertain items | measured (live) | `SyncResult` and the board |
| "five portals, separate logins" | fact about TUKE | course pages, Moodle, MAIS, mail, Teams |
| live deadline change in Moodle/mail | simulated | simulator admin panel |

Rule: only numbers that came out of the app or the stopwatch are called "measured"; anything else is
"estimated" or "simulated" and is labelled so.

## 3. Pitch – 3 minutes (rehearse 3× on Sunday morning)

| Time | Who | What is on screen | Line |
|---|---|---|---|
| 0:00 | Richard | title slide | "Every Sunday evening: what do I have to submit this week? Five portals, five logins." |
| 0:10 | A + stopwatch | manual search on the real UX course page | "Let's try one course by hand…" – stop at ~0:30 |
| 0:30 | B | EasySchool → **Sync** | "One click. Real course pages plus Moodle, MAIS, mail and timetable." |
| 0:50 | Tomáš | task card with quote | "Every deadline has its source. 'Before the 6th lab' becomes a date from the real semester calendar." |
| 1:15 | Tomáš | conflict card | "Moodle says Wednesday, the teacher's mail says Friday – EasySchool shows both quotes and asks." |
| 1:35 | Vlad | simulator admin → move deadline → Sync | "The teacher just moved a deadline…" → card turns *changed*, Discord beeps |
| 2:05 | Dmytro | confirm → calendar export → Will I pass? | "Confirmed tasks go to the calendar. And ISI: 16 more points needed." |
| 2:30 | Richard | real vs simulated slide | "Course pages, calendar and AI are real; Moodle and MAIS are simulated behind the same API a real Moodle uses. Next: real Moodle token, browser extension, other schools – and the same engine for employees." |
| 2:55 | all | – | "EasySchool. Make the Sunday panic disappear." |

Before the pitch: start the stack, set the demo preset in `.env` (see `.env.example`), press
**Sync** once (warms the AI results) and run `python scripts/e2e_check.py` (all PASS), reset the simulator
(`/admin/` → Reset).

Backup: if anything fails live, play the recorded video from the same point.
