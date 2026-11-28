# AI module (`backend/app/ai/`) – owner: Tomáš

Turns unstructured school sources (teacher e-mails, real course web pages) into
CONTRACT.md `Task`s with **verified quotes**, plus credit rules for "Will I pass?".
Structured sources (Moodle-sim, MAIS-sim) are mapped by the backend without AI.

**Guarantee: the AI never silently invents.** Every item carries a verbatim quote from its
source and code (not the model) checks it (`evidence[].quote_verified`). Unverified quotes, unknown
dates, unknown courses and low confidence (< 0.6) are flagged `uncertain` for human review.

## Use from the backend (`/api/sync`)

```python
from app.ai.extract import extract_mails
from app.ai.refresh import refresh_course_pages
from app.ai.tasks import merge_across_sources, public, resolve_relative, to_task

courses = [{"code": e["course_code"], "name": e["course_name"]} for e in mais_enrollments]
mails = extract_mails(sim_messages, mail_base_url=SIM_BASE_URL, courses=courses)
pages = refresh_course_pages(courses=courses)              # all real course pages, polite

tasks = moodle_tasks                                         # backend's own Moodle mapping
tasks += [to_task(i) for i in mails["items"]]
tasks += [to_task(i) for p in pages for i in p["items"]]
tasks = [resolve_relative(t, semester, occurrences) for t in tasks]   # /semester, /timetable.json
board = [public(t) for t in merge_across_sources(tasks)]   # one card per obligation, conflicts

# Source status for SyncResult: mails["errors"], p["status"] ("ok" | "stale" | "error")
# Course fields: p["pass_rules"].points_needed / points_max / pass_rules_text
```

| Module | What it does |
|---|---|
| `extract.py` | `extract(text, source)`, `extract_mail(msg)`, `extract_mails(msgs)`, `extract_course_page(url)` – PERUN JSON extraction -> verified `Item`s; course mapping to the student's courses; cache |
| `quotes.py` | quote check: exact / normalized (diacritics) / partial / missing -> confidence factor |
| `deadlines.py` | Slovak + ISO dates -> ISO with Europe/Bratislava offset; relative deadline detection |
| `tasks.py` | `to_task()`, `resolve_relative()` (week N, next lab, end of semester), `merge_across_sources()` (same task from Moodle + mail -> one card, different deadlines -> `conflict`) |
| `pages.py` | polite fetching of public course pages (profile fetch policy, 10 s/host), HTML -> text, change detection, offline snapshots |
| `refresh.py` | `refresh_course_pages()` – re-check every course page on each sync |
| `pass_rules.py` | `extract_pass_rules()` – credit rules (21/40, point split) with code checks + regex fallback |
| `warmup.py` | warm the cache before a demo |
| `eval/` | evaluation set (29 simulated mails, hand-labelled) + `run_eval.py` |
| `service.py`, `prompts.py`, `client.py` | v1 analyze/chat, all prompts, PERUN client + model settings |

## Resilience (a failing source never fails the sync)

- Extraction model `gpt-oss-120b` (fast) -> fallback `deepseek-v4.1-flash`; 60 s timeout, 2 retries.
- If PERUN is down for every model: `AIUnavailable` for that source only (`extract_mails` lists it in
  `errors`, `refresh_course_pages` sets `status: "error"`), then a 60 s cool-down fails fast instead
  of waiting ~30 s per source (measured: 4 pages 119 s -> 16 s).
- Course pages offline -> cached copy or committed `snapshots/` (`status: "stale"`).
- Credit rules: regex fallback when PERUN fails.
- Results are cached by content hash (`.cache/`), so unchanged sources never call PERUN again.

## Demo

```powershell
cd backend
python -m app.ai.warmup                       # before the demo: ~35 s once, then ~0 s
python -m app.ai.try_extract https://kurzy.kpi.fei.tuke.sk/kp/pages/info.html --course KP
python -m app.ai.eval.run_eval --no-cache --runs 3
```
In Docker: `docker compose exec backend python -m app.ai.warmup --sim http://simulator:8100`.

## Measured (2026-11-28)

| What | Result | Data |
|---|---|---|
| Obligations found in mails (recall) | 1.0 (12/12), 3/3 runs | **simulated** mails |
| Invented items (precision) | 1.0 (0 false positives), noise mails 17/17 clean | **simulated** mails |
| Deadline / course correct | 1.0 / 1.0 | **simulated** mails |
| Quotes verified verbatim | 100 % | simulated mails + real pages |
| Real course pages (KP, DBS, UX) | all submissions with week + points; credit rules 21/40 with correct split | **real** public pages |
| Speed | ~0.7 s per mail, ~2 s per course page | gpt-oss-120b, effort low |
| Demo conflict | UX part 2: Moodle Wed 2.12 vs teacher mail Fri 4.12 -> one `conflict` card | **simulated** |

Details: `eval/README.md`.

## Settings (`.env` in the repo root)

| Variable | Default | |
|---|---|---|
| `PERUN_API_KEY` | – | your own key (never commit) |
| `PERUN_EXTRACT_MODEL` / `PERUN_EXTRACT_EFFORT` | `gpt-oss-120b` / `low` | extraction model |
| `PERUN_FALLBACK_MODEL` | `deepseek-v4.1-flash` | `none` disables |
| `AI_CACHE` / `AI_CACHE_DIR` | `1` / `app/ai/.cache` | `AI_CACHE=0` always calls PERUN |
| `SCHOOL_PROFILE` | `config/school-tuke-fei.json` | course pages + fetch policy |

## Tests

`pytest app/ai/tests` – offline (PERUN is faked), covers quotes, dates, extraction, merge and
conflicts, relative deadlines, pages, credit rules, resilience and the eval matcher.

## Known limits

- Exam points (`exam_points_max`) are sometimes missed on course pages (UX "max. 60 bodov").
- "piatok 23:59" without a date stays unresolved (the matching task still merges into the card).
- The mail eval uses the simulator's synthetic mails; real mailboxes are out of scope (no access).
