import json

from app.ai.extract import mail_text
from app.ai.tools.eval import run_eval

COURSES = {"UX": "Používateľské rozhrania a používateľský zážitok"}


def pred(kind="assignment", deadline=None, **kw):
    return {"kind": kind, "title": kw.pop("title", "x"), "deadline": deadline, "flags": [], **kw}


def test_exact_match_all_fields_ok():
    gold = {"expected": [{"kind": ["assignment"], "course": "UX", "deadline": "2026-12-04T23:59",
                          "points_max": 10}]}  # fmt: skip
    p = pred(deadline="2026-12-04T23:59:00+01:00", course_code="UX", points_max=10)
    s = run_eval.score_mail([p], gold, COURSES)
    assert s["found"] == 1 and s["false_positives"] == []
    assert s["matched"][0]["checks"] == {"deadline": True, "course": True, "points": True}


def test_wrong_deadline_and_course_by_name():
    gold = {"expected": [{"kind": ["assignment"], "course": "UX", "deadline": "2026-12-04T23:59"}]}
    p = pred(deadline="2026-12-02T23:59:00+01:00", course_name="Používateľské rozhrania a ...")
    checks = run_eval.score_mail([p], gold, COURSES)["matched"][0]["checks"]
    assert checks == {"deadline": False, "course": False}
    p["course_name"] = "Používateľské rozhrania a používateľský zážitok"
    assert run_eval.score_mail([p], gold, COURSES)["matched"][0]["checks"]["course"] is True


def test_missing_and_false_positive_and_optional():
    gold = {"expected": [{"kind": ["exam"], "deadline": None}], "optional": ["other"]}
    preds = [pred("assignment"), pred("other")]
    s = run_eval.score_mail(preds, gold, COURSES)
    assert s["found"] == 0 and s["expected"] == 1
    assert [p["kind"] for p in s["false_positives"]] == ["assignment"]  # "other" is optional


def test_noise_mail_and_multi():
    assert run_eval.score_mail([], {"expected": []}, COURSES)["false_positives"] == []
    gold = {"expected": [{"kind": ["exam_registration"], "deadline_any": [None], "multi": True}]}
    s = run_eval.score_mail([pred("exam_registration"), pred("exam_registration")], gold, COURSES)
    assert s["found"] == 1 and s["false_positives"] == []


def test_relative_and_uncertain_checks():
    gold = {
        "expected": [{"kind": ["other"], "deadline": None, "relative": True, "uncertain": True}]
    }
    p = pred("other", deadline_relative=True, flags=["uncertain"])
    assert run_eval.score_mail([p], gold, COURSES)["matched"][0]["checks"] == {
        "deadline": True,
        "uncertain": True,
    }


def test_summary_counts():
    gold_mails = {"a": {"expected": [{"kind": ["assignment"]}]}, "b": {"expected": []}}
    scores = {
        "a": run_eval.score_mail([pred()], gold_mails["a"], COURSES),
        "b": run_eval.score_mail([pred("other")], gold_mails["b"], COURSES),
    }
    s = run_eval.summarize(scores, gold_mails)
    assert s["recall"] == 1.0 and s["precision"] == 0.5
    assert s["noise_mails"] == 1 and s["noise_mails_clean"] == 0


def test_eval_data_is_consistent():
    mails = json.loads(run_eval.MAILS.read_text(encoding="utf-8"))["mails"]
    gold = json.loads(run_eval.GOLD.read_text(encoding="utf-8"))
    assert {m["id"] for m in mails} == set(gold["mails"])
    for entry in gold["mails"].values():
        for g in entry["expected"]:
            assert g["kind"] and ("deadline" in g or "deadline_any" in g)
            assert g.get("course") is None or g["course"] in gold["courses"]


def test_mail_text_has_header_and_body():
    text = mail_text({"from_name": "Doc", "subject": "UX", "date": "2026-11-26", "body": "Ahoj"})
    assert text == "Od: Doc\nPredmet: UX\nDátum: 2026-11-26\n\nAhoj"
