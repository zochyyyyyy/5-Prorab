# AI evaluation set

Measures `extract()` on the **simulated** school mailbox (synthetic data, no real student).

- `mails.json` – frozen snapshot of the 29 simulator mails (`simulator/app/seed.json`, rendered
  with `SIM_NOW=2026-11-29T20:00:00`, base week = semester week 11).
- `gold.json` – hand-labelled expected obligations per mail (12 obligations, 17 mails with none:
  grades, newsletter, menu, events, optional survey/consultations, library, Erasmus).
- `run_eval.py` – runs `extract_mail()` on every mail and scores it against the gold labels.
- `results/<model>_<effort>.json` – last measurement (summaries of all runs + predictions).

```powershell
cd backend
python -m app.ai.tools.eval.run_eval --no-cache --runs 3
python -m app.ai.tools.eval.run_eval --model deepseek-v4.1-flash --effort low --only msg-001 msg-004
```

Needs your own PERUN key in the repo-root `.env`. Matching: a predicted item matches a gold item
of the same mail when its kind is allowed; then deadline (local minutes), course, points and the
`uncertain` flag are checked. Extra predictions are false positives unless the mail allows that
kind as optional.

## Latest result – measured on simulated mails (2026-11-28 17:00, gpt-oss-120b, effort low, 3 runs)

| Metric | Value |
|---|---|
| Recall (obligations found) | 1.0 (12/12) in 3/3 runs |
| Precision (no invented items) | 1.0 (0 false positives) in 3/3 runs |
| Deadline correct | 1.0 |
| Course correct | 1.0 (was 0.909 before the title word-stem fallback for msg-029) |
| Unknown date flagged `uncertain` | 1.0 |
| Noise mails with no false item | 17/17 |
| Quotes verified verbatim in code | 1.0 |
| Latency per mail | 0.7 s mean (4.8–8.9 s in single runs under PERUN load) |

## Credit rules ("Will I pass?") – real course pages, measured 2026-11-28

`python -m app.ai.pass_rules` on `snapshots/`: KP, DBS and UX all 21/40 points with the correct
split (KP 3×10 + activity 10, DBS assignment 27 + test 13, UX assignment 30 + activity 10),
quotes verified, all code checks passed; UX overview (no rules) -> none. Missed: UX exam
"max. 60 bodov" (`exam_points_max` stays null).

Cases covered: deadline conflict (teacher mail vs Moodle reminder), relative deadline
("do budúceho cvičenia"), week-number deadline ("do konca 13. týždňa"), date announced later,
assignment announced only by mail, exam registration opened, Teams copy without a due date.
