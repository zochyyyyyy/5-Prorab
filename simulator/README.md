# EasySchool SIMULATOR (port 8100)

**SIMULATION** of the TUKE portals the EasySchool app cannot access in the demo: Moodle Web
Services, the MAIS study system, the school mailbox (Teams/Moodle/MAIS/teacher notifications)
and the timetable. The backend calls it over HTTP. Every HTML page shows a **SIMULATION** badge.

| Real | Simulated (fictional) |
|---|---|
| Course codes and names (KPI FEI TUKE, 3rd year Bc. Informatika) | Student *Jana Študentová* (id 100001), all teachers, e-mails |
| Semester calendar ZS 2026/27 (`GET /semester`, source schedule.kpi.fei.tuke.sk) | Assignments, deadlines, grades, exam terms, rooms, timetable slots |
| UX course rules (from the public course page kurzy.kpi.fei.tuke.sk/ux) | Everything in Moodle, MAIS and the mailbox |

## Run

```powershell
cd simulator
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --port 8100 --reload
```

Open <http://localhost:8100/admin/> (live-demo control panel). Swagger: <http://localhost:8100/docs>.

| Env var | Default | Meaning |
|---|---|---|
| `SIM_NOW` | real time | Freeze "now", ISO datetime (naive = Europe/Bratislava), e.g. `2026-11-29T20:00:00` |
| `SIM_MOODLE_TOKEN` | `demo-moodle-token` | Expected Moodle `wstoken` |

Tests and lint: `python -m pytest` · `ruff check .` · `ruff format --check .`

## Time base

- State is built in memory from `app/seed.json` at startup and on `POST /admin/api/reset`.
- `base_monday` = Monday of the current ISO week; **on Saturday/Sunday the next Monday** (the
  persona checks the coming week on Sunday evening). Seed dates are relative to it
  (`{"week": 0, "weekday": 3, "time": "23:59"}`, weekday 0 = Monday).
- Some dates are anchored to the semester calendar (`semester_week`, e.g. UX part 3 "do konca
  12. týždňa") or to the exam period (`exam_week`). Exam terms are always inside the exam period.
- If `base_monday` is inside the real teaching period (21 Sep – 18 Dec 2026), the real calendar
  is used. Otherwise the calendar is shifted by whole weeks so the base week is week 11
  (`/semester` then says `"is_real": false`).
- All datetimes are ISO 8601 with offset, Europe/Bratislava. Moodle uses unix timestamps.
- Errors (non-Moodle): HTTP 4xx with `{"error": "message"}` (the simulator does not send the `code` field that CONTRACT.md defines for the backend).

## Endpoints

```
GET  /health                       {"status":"ok","now":ISO,"base_monday":"YYYY-MM-DD",...}
GET  /semester                     real KPI calendar + teaching_weeks[] (week -> dates)
GET|POST /moodle/webservice/rest/server.php   Moodle WS REST (see below)
GET  /mais/api/student
GET  /mais/api/enrollments
GET  /mais/api/exam-terms[?course=UX]     GET /mais/api/exam-terms/{id}
POST /mais/api/exam-terms/{id}/register | /unregister   (409 if full / not open)
GET  /mais/api/grades
GET  /mail/api/messages[?since=ISO&system=teacher&limit=N]   sorted by date desc
GET  /mail/api/messages/{id}
GET  /timetable.ics                RFC 5545, VTIMEZONE, weekly RRULE until 18 Dec 2026
GET  /timetable.json[?week=0]      slots + concrete occurrences of a week (relative to base)
GET  /admin/api/state              everything (incl. seed notes explaining the story)
GET  /admin/api/events[?since_id=N]
PATCH /admin/api/assignments/{id}  {"due_iso"?, "name"?, "status"?: "new"|"submitted", "grade"?}
PATCH /admin/api/exam-terms/{id}   {"registered"?, "capacity"?, "is_registered"?}
POST /admin/api/mail               {"from_name","subject","body","system"}
GET  /admin/api/scenarios          POST /admin/api/scenarios/{name}
POST /admin/api/reset
HTML: /  /admin/  /moodle/  /mais/  /mail/
```

### Moodle Web Services

Same shape as real Moodle 4.x (`moodlewsrestformat=json`), so a real Moodle URL + token can
replace it. Params via query string or `application/x-www-form-urlencoded` POST, arrays as
`courseids[0]=201&courseids[1]=203`. Errors are **HTTP 200** with a Moodle exception object:

```json
{"exception":"moodle_exception","errorcode":"invalidtoken","message":"Invalid token - token not found"}
```

Unknown function → `dml_missing_record_exception`/`invalidrecord`; missing argument →
`invalid_parameter_exception`/`invalidparameter`.

| wsfunction | Args | Returns |
|---|---|---|
| `core_webservice_get_site_info` | – | `{userid: 100001, fullname, sitename: "TUKE Moodle SIMULATION", functions[], ...}` |
| `core_enrol_get_users_courses` | `userid` | `[{id, shortname, fullname, visible, startdate, enddate, ...}]` (5 courses, ids 201–205) |
| `mod_assign_get_assignments` | `courseids[]` (optional = all) | `{courses:[{id, fullname, shortname, assignments:[{id, cmid, course, name, intro (HTML), duedate, allowsubmissionsfromdate, cutoffdate, grade (max points)}]}], warnings:[]}` |
| `mod_assign_get_submission_status` | `assignid` | `{lastattempt:{submission:{status:"new"\|"submitted", timemodified}, graded, gradingstatus}, feedback?:{grade:{grade:"11.00000"}, gradefordisplay, plugins}}` |
| `core_calendar_get_action_events_by_timesort` | `timesortfrom`, `timesortto`, `limitnum` (≤50), `aftereventid` | `{events:[{id, name, eventtype:"due", timesort, course:{id, fullname}, url, instance (= assign id), overdue}], firstid, lastid}` |
| `gradereport_user_get_grade_items` | `courseid`, `userid` | `{usergrades:[{courseid, userid, gradeitems:[{id, itemname, itemtype, graderaw, grademax, percentageformatted}]}]}` – last item `itemtype:"course"` is the total |

Notes: like real Moodle, `feedback.grade.grade` is a **string**, `percentageformatted` uses the
Slovak format (`"40,00 %"`), and the calendar returns only **actionable** items (not submitted,
not graded; missed ones have `overdue: true`). Assignments not yet published in Moodle are
invisible everywhere in the Moodle API.

```bash
B=http://localhost:8100/moodle/webservice/rest/server.php; T=demo-moodle-token
curl "$B?wstoken=$T&moodlewsrestformat=json&wsfunction=core_webservice_get_site_info"
curl "$B?wstoken=$T&moodlewsrestformat=json&wsfunction=core_enrol_get_users_courses&userid=100001"
curl -X POST "$B" -d wstoken=$T -d moodlewsrestformat=json \
     -d wsfunction=mod_assign_get_assignments -d "courseids[0]=201" -d "courseids[1]=203"
curl "$B?wstoken=$T&moodlewsrestformat=json&wsfunction=mod_assign_get_submission_status&assignid=2101"
curl "$B?wstoken=$T&moodlewsrestformat=json&wsfunction=core_calendar_get_action_events_by_timesort&timesortfrom=$(date +%s)&limitnum=20"
curl "$B?wstoken=$T&moodlewsrestformat=json&wsfunction=gradereport_user_get_grade_items&courseid=201&userid=100001"
```

### MAIS, mail, timetable

```bash
curl http://localhost:8100/mais/api/student
curl http://localhost:8100/mais/api/enrollments          # pass_rules, points_needed, points_max, moodle_course_id
curl "http://localhost:8100/mais/api/exam-terms?course=MSP"
curl http://localhost:8100/mais/api/grades
curl "http://localhost:8100/mail/api/messages?since=2026-11-26T00:00:00%2B01:00"
curl http://localhost:8100/mail/api/messages/msg-001
curl http://localhost:8100/timetable.ics
curl "http://localhost:8100/timetable.json?week=0"
curl http://localhost:8100/semester
```

Exam term: `{id, course_code, course_name, kind, date, room, capacity, registered, free, is_full,
registration_open, registration_close, registration_state: "not_open"|"open"|"closed",
is_registered, examiner, note}`.
Mail: `{id, from_name, from_email, to, subject, date, body (plain text), system, read}` with
`system` in `teams|moodle|mais|teacher|faculty|other`. `since` is inclusive (`date >= since`).

### Admin (live demo)

```bash
A=http://localhost:8100/admin/api
curl -X PATCH $A/assignments/2302 -H "Content-Type: application/json" -d '{"due_iso":"2026-12-04T23:59"}'
curl -X PATCH $A/exam-terms/4 -H "Content-Type: application/json" -d '{"registered":29}'
curl -X POST $A/mail -H "Content-Type: application/json" \
     -d '{"from_name":"doc. Ing. Marek Vzorový, PhD.","subject":"UX – zmena miestnosti","body":"...","system":"teacher"}'
curl -X POST $A/scenarios/move-deadline
curl "$A/events?since_id=0"
curl -X POST $A/reset
```

Every change appends an event `{id, at, kind, source, description, ref}`; ids keep growing
across resets, so poll `GET /admin/api/events?since_id=<last seen>` to show "changed".

| Scenario | Effect |
|---|---|
| `move-deadline` | MSP "Etapa 3" due +2 days in Moodle **and** a teacher mail about it |
| `new-assignment` | ISI bonus assignment 2105 (announced earlier only by mail) appears in Moodle + Moodle mail |
| `exam-filling-up` | ISI exam term 1 → capacity − 1 |
| `grade-published` | MSP "Etapa 2" graded 11/15 + Moodle notification mail |

A scenario that was already applied returns `{"applied": false}`; use reset.

## Demo story (what EasySchool should find)

Persona checks the coming week on Sunday 29 Nov 2026 evening (base week = semester week 11).

- 5 Moodle deadlines this week (SMART-IoT protocol Tue 13:00, UX part 2 Wed, MSP stage 3 Thu,
  BProj report Fri 12:00, ISI assignment 3 Sun).
- **Conflict:** `msg-001` (+ Teams `msg-007`) moves UX part 2 to Friday, Moodle still says Wednesday
  (`msg-008` Moodle reminder repeats the old date).
- **Relative deadline:** `msg-002` "do budúceho cvičenia" → next SMART-IoT lab (timetable, Tue 13:00).
- **Ambiguous:** `msg-004` MSP presentations "termín upresním neskôr".
- **Not in Moodle yet:** `msg-005` ISI bonus assignment (scenario `new-assignment` publishes it).
- **Week-number deadlines:** UX part 3 "do konca 12. týždňa" (Moodle intro), `msg-029` BProj
  outline "do konca 13. týždňa" (mail only) → resolve with `GET /semester`.
- **Exam terms published:** `msg-006` (MAIS); MSP term 4 is 28/30 (almost full).
- **At risk:** ISI – 9 of 25 points, 20 still available (`msg-011` warning).
- Noise: newsletter, canteen menu, job fair, futsal, survey, library reminder, Erasmus.

`GET /admin/api/state` includes a `note` on seed mails/assignments that explains each case
(handy for an evaluation set). Rename courses only in `seed.json` → `courses[].name`; mails use
`{{course:CODE}}` placeholders.
