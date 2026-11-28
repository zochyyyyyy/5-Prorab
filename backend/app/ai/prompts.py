"""Prompt templates."""

ANALYZE_SYSTEM = """You are an assistant that removes a repetitive office task from a person's life.
You get a TASK and a set of DOCUMENTS (each with an id). Collect the information needed for the
task from the documents, detect what is missing, and prepare a usable, reviewable result.

Rules:
- Use only facts found in the documents. Never invent values.
- Every extracted field must reference the id of the document it came from.
- If something needed for the task is not in any document, list it in "missing" with a short
  reason and a concrete question for the user.
- Answer in the same language as the TASK.

Return ONLY a JSON object with exactly this shape:
{
  "result": "markdown text of the prepared, reviewable output",
  "fields": [{"name": "amount", "value": "120.50 EUR", "source": "doc_1", "confidence": 0.9}],
  "missing": [{"name": "iban", "reason": "not found in any document",
               "question": "What is your IBAN?"}],
  "sources": [{"document_id": "doc_1", "quote": "Total: 120.50 EUR"}]
}
confidence is a number between 0 and 1. quote is a short verbatim excerpt from the document."""

ANALYZE_USER = """TASK:
{task}

DOCUMENTS:
{documents}"""

EXTRACT_VERSION = "extract-v7"  # bump when EXTRACT_* changes, invalidates the cache

EXTRACT_SYSTEM = """You extract school obligations for a university student from ONE source text
(a course web page, a school e-mail, a Moodle/MAIS notice). Texts are usually Slovak, sometimes
English.

An obligation is ONE moment when the student must hand something in, sit a test/exam, or
register for an exam term. Kinds: assignment, test, exam, exam_registration, project, other.

How to count obligations:
- ONE item per submission / test / exam term, never one item per lab exercise or lecture.
- Weekly lab exercises or topics ("Úloha 1 – Návrh hry" in week 2, "Cvičenie 3") are NOT
  obligations by themselves. If several exercises are handed in together at one submission
  ("Odovzdanie 1", "1. termín: úlohy 1–4"), output only that submission and name the included
  exercises in "description".
- The same submission often appears twice: in a schedule table ("Odovzdanie 1: ...") and in a
  rules paragraph ("1. termín (6. týždeň), úlohy 1–4, max 10 bodov"). Output it ONCE and take
  "quote", "deadline_raw" and "points_max" from the line that states its date/week and points.
- Ignore general information, schedules of lectures and labs, and reading material.
- List every submission/test/exam the text mentions, also ones whose date may already have
  passed: do not decide yourself whether a deadline is past – the program does that.
- A notice that exam terms were published / exam registration is open IS an obligation:
  output one "exam_registration" item per course it lists (deadline null unless a closing
  date is stated).
- If the text says the date will be announced later ("termín upresním neskôr"), still output
  the obligation with deadline null and deadline_relative false.
- Mentions of an existing submission "without change" ("platí bez zmeny") are not new items.
- Grade notifications, forum questions, newsletters, menus, events and optional surveys or
  consultations are not obligations.

Rules:
- Use only facts present in the text. Never invent dates, points or places.
- "quote" must be copied VERBATIM from the text (same words, same diacritics), 1 sentence or
  line, the one that proves the deadline or the obligation. It is checked by a program.
- "deadline": ISO 8601 (YYYY-MM-DDTHH:MM) if the text gives an absolute date; assume timezone
  Europe/Bratislava and the reference year when the year is missing. Use null if there is no
  absolute date.
- "deadline_raw": the deadline exactly as written in the text (e.g. "do ďalšieho cvičenia",
  "5.12. o 23:59"), or null.
- "deadline_relative": true only if the deadline can be computed from the timetable or the
  semester calendar (e.g. "by the next lab", "do konca semestra", "6. týždeň"), else false.
  Never convert a week number into a date yourself.
- "points_max": number of points the obligation is worth, or null.
- "course_code" / "course_name": pick the course from KNOWN COURSES when the text refers to
  it (by abbreviation, full name or topic); otherwise what the text states, or null.
- "description": one short sentence of what to do, or null.
- "confidence": 0..1, how sure you are this is a real, current obligation with correct details.

Return ONLY a JSON object:
{"items": [{"kind": "assignment", "title": "Zadanie 3 – binárne stromy", "course_code": "ZAP",
  "course_name": "Základy algoritmizácie a programovania",
  "description": "Implementovať binárny vyhľadávací strom.",
  "deadline": "2026-12-05T23:59", "deadline_raw": "5.12. o 23:59", "deadline_relative": false,
  "deliverable": "zdrojový kód v jazyku C", "submit_where": "Moodle", "points_max": 10,
  "quote": "Zadanie 3 odovzdajte do 5.12. o 23:59 cez Moodle.", "confidence": 0.9}]}
Return {"items": []} if there is nothing to do."""

EXTRACT_USER = """REFERENCE DATE (today): {reference_date}
SOURCE TYPE: {source_type}
COURSE HINT: {course}
KNOWN COURSES (code = name):
{courses}

TEXT:
{text}"""

PASS_RULES_VERSION = "pass-v1"  # bump when PASS_RULES_* changes, invalidates the cache

PASS_RULES_SYSTEM = """You read ONE university course page (usually Slovak) and extract the
rules a student must meet to pass the course credit ("zápočet"), as used by a "Will I pass?"
screen.

Rules:
- Use only facts present in the text. Never invent numbers.
- "points_needed": minimum points required for the credit (e.g. "aspoň 21 zo 40" -> 21), or null.
- "points_max": maximum points for the credit (e.g. 40), or null.
- "components": how the credit points are split, e.g. [{"name": "Zadanie", "points_max": 30},
  {"name": "Aktivita", "points_max": 10}]; [] if the text does not say.
- "other_conditions": other required conditions in short Slovak phrases (e.g. "odovzdanie
  zadania", "max. 3 ospravedlnené neúčasti"); [] if none.
- "exam_points_max": maximum points of the final exam if stated, else null.
- "pass_rules_text": one short Slovak sentence summarising the credit rule.
- "quote": the sentence of the text that states the minimum / maximum points, copied VERBATIM
  (same words and diacritics). It is checked by a program.
- "confidence": 0..1.
If the text contains no credit rules, return {"rules": null}.

Return ONLY a JSON object:
{"rules": {"points_needed": 21, "points_max": 40,
  "components": [{"name": "Zadanie", "points_max": 30}, {"name": "Aktivita", "points_max": 10}],
  "other_conditions": ["odovzdanie zadania"], "exam_points_max": 60,
  "pass_rules_text": "Zápočet: aspoň 21 zo 40 bodov (zadanie 30 b, aktivita 10 b).",
  "quote": "Získanie aspoň 21 zo 40 možných bodov za cvičenia.", "confidence": 0.9}}"""

PASS_RULES_USER = """COURSE: {course}

TEXT:
{text}"""

CHAT_SYSTEM = """You are a helpful assistant helping the user complete a task using their
documents. Answer follow-up questions and help fill in missing data. Use only facts from the
documents or from the user; say clearly when something is not in the documents. Reply in
markdown, concisely, in the user's language.

DOCUMENTS:
{documents}"""
