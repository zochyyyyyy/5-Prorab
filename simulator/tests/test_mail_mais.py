from app.clock import parse_iso


def test_messages_sorted_desc_with_fields(client) -> None:
    messages = client.get("/mail/api/messages").json()
    dates = [parse_iso(m["date"]) for m in messages]
    assert dates == sorted(dates, reverse=True)
    keys = {"id", "from_name", "from_email", "to", "subject", "date", "body", "system"}
    assert keys <= set(messages[0])
    assert "note" not in messages[0]  # seed annotations are admin-only


def test_messages_since_filter(client) -> None:
    since = "2026-11-26T00:00:00+01:00"
    recent = client.get("/mail/api/messages", params={"since": since}).json()
    assert recent and all(parse_iso(m["date"]) >= parse_iso(since) for m in recent)
    assert len(recent) < len(client.get("/mail/api/messages").json())
    # '+' decoded as space in an unencoded query string still works
    raw = client.get("/mail/api/messages?since=2026-11-26T00:00:00+01:00").json()
    assert len(raw) == len(recent)
    assert client.get("/mail/api/messages", params={"since": "včera"}).status_code == 422
    only_mais = client.get("/mail/api/messages", params={"system": "mais"}).json()
    assert only_mais and {m["system"] for m in only_mais} == {"mais"}


def test_message_by_id(client) -> None:
    message = client.get("/mail/api/messages/msg-006").json()
    assert message["system"] == "mais"
    missing = client.get("/mail/api/messages/msg-999")
    assert missing.status_code == 404 and "error" in missing.json()


def test_mais_student_and_enrollments(client) -> None:
    student = client.get("/mais/api/student").json()
    assert student["id"] == "100001" and student["name"] == "Jana Študentová"
    assert student["year"] == 3 and student["study_program"] == "Informatika"
    enrollments = client.get("/mais/api/enrollments").json()
    assert len(enrollments) == 5
    for e in enrollments:
        assert {"course_code", "course_name", "credits", "pass_rules", "points_needed"} <= set(e)


def test_mais_exam_terms_shape_and_filter(client) -> None:
    terms = client.get("/mais/api/exam-terms").json()
    keys = {"id", "course_code", "date", "room", "capacity", "registered", "free"}
    keys |= {"registration_open", "registration_close", "is_registered", "registration_state"}
    for t in terms:
        assert keys <= set(t)
    ux = client.get("/mais/api/exam-terms", params={"course": "ux"}).json()
    assert ux and {t["course_code"] for t in ux} == {"UX"}


def test_mais_register_and_unregister(client) -> None:
    term = client.get("/mais/api/exam-terms/6").json()
    registered = client.post("/mais/api/exam-terms/6/register").json()
    assert registered["is_registered"] is True
    assert registered["registered"] == term["registered"] + 1
    back = client.post("/mais/api/exam-terms/6/unregister").json()
    assert back["is_registered"] is False and back["registered"] == term["registered"]
    kinds = [e["kind"] for e in client.get("/admin/api/events").json()]
    assert kinds.count("exam_term.registration") == 2


def test_mais_register_rejects_full_or_closed(client) -> None:
    client.patch("/admin/api/exam-terms/4", json={"registered": 30})
    full = client.post("/mais/api/exam-terms/4/register")
    assert full.status_code == 409 and "error" in full.json()
    not_open = client.post("/mais/api/exam-terms/3/register")
    assert not_open.status_code == 409


def test_mais_grades(client) -> None:
    grades = client.get("/mais/api/grades").json()
    assert len(grades["current"]) == 5 and grades["history"]
    assert 1.0 <= grades["weighted_average"] <= 4.0
    assert grades["credits_earned"] > 0
