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

## 2. Hassle Receipt – how to measure (today, before 20:00)

Who: one teammate who did NOT build the feature. Tools: stopwatch, a sheet of paper.

**Before (manual):**
1. Start the stopwatch. Using your OWN real student accounts, find every obligation for the next 7 days
   across: all course pages, Moodle, MAIS, school mail, Teams.
2. Write each obligation into a calendar the way you normally would.
3. Stop. Record: total minutes, number of portals opened, number of logins, number of calendar entries
   typed, number of obligations found, anything missed or unclear.

**After (EasySchool):** open EasySchool → Sync → review flagged items → confirm → export calendar. Record minutes.

**Rules:** only the NUMBERS go into the slides and `/api/receipt`, never personal data. Label every
number `measured`, `estimated` or `simulated`. If we run out of time to measure something, it is
`estimated` – never presented as measured.

| Item | Before | After | Kind |
|---|---|---|---|
| Time to know the week's obligations | X min | X min | measured |
| Portals / logins | X / X | 1 / 0 | measured |
| Calendar entries typed by hand | X | 0 | measured |
| Deadline changes noticed automatically | 0 | yes (live demo) | simulated |

## 3. Pitch – 3 minutes (rehearse 3× on Sunday morning)

| Time | Who speaks | What is on screen | Line |
|---|---|---|---|
| 0:00 | Richard | Receipt slide | "Every Sunday, X minutes in Y portals just to know what to submit." |
| 0:20 | Richard | EasySchool → **Sync** | "One click. Real course pages plus Moodle, MAIS, mail, timetable." |
| 0:50 | Tomáš | task card with quote | "Every deadline has its source. 'Week 6' and 'next lab' are resolved from the timetable." |
| 1:15 | Tomáš | conflict card | "Moodle says Friday, the teacher's mail says Thursday – EasySchool shows both and asks." |
| 1:35 | Vlad | admin panel → move deadline | "The teacher just moved a deadline…" → card turns *changed*, Discord beeps |
| 2:05 | Dmytro | confirm → calendar → Will I pass? | "Confirmed tasks go to the calendar. And: you need 7 more points in KP." |
| 2:30 | Richard | real vs simulated slide | "Course pages and AI are real; Moodle and MAIS are simulated behind the same API a real Moodle uses. Next: real Moodle token, browser extension, other schools – and the same engine for employees." |
| 2:55 | all | – | "EasySchool. Make the Sunday panic disappear." |

Backup: if anything fails live, play the recorded video from the same point.
