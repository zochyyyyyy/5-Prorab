import re

from app.timetable import escape_text, fold


def unfold(text: str) -> list[str]:
    """RFC 5545 unfolding: CRLF followed by a single space/tab is removed."""
    return re.sub(r"\r\n[ \t]", "", text).split("\r\n")


def vevents(lines: list[str]) -> list[dict[str, str]]:
    events, current = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            current = {}
        elif line == "END:VEVENT":
            events.append(current)
            current = None
        elif current is not None and ":" in line:
            name, value = line.split(":", 1)
            current[name] = value
    return events


def test_fold_is_octet_safe_and_reversible() -> None:
    line = "DESCRIPTION:" + "Používateľské rozhrania a používateľský zážitok – " * 5
    folded = fold(line)
    for physical in folded.split("\r\n"):
        assert len(physical.encode("utf-8")) <= 75
    assert unfold(folded) == [line]


def test_escape_text() -> None:
    assert escape_text("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"


def test_ics_is_valid_rfc5545(client) -> None:
    response = client.get("/timetable.ics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    raw = response.content.decode("utf-8")
    assert raw.startswith("BEGIN:VCALENDAR\r\n") and raw.endswith("END:VCALENDAR\r\n")
    assert "\n" not in raw.replace("\r\n", "")  # only CRLF line breaks
    for physical in raw.split("\r\n"):
        assert len(physical.encode("utf-8")) <= 75
    lines = unfold(raw)
    assert "VERSION:2.0" in lines and "BEGIN:VTIMEZONE" in lines
    assert "TZID:Europe/Bratislava" in lines
    events = vevents(lines)
    assert len(events) == 9  # 5 courses: 4x lecture+lab, BProj consultation
    for e in events:
        assert e["RRULE"] == "FREQ=WEEKLY;UNTIL=20261218T225959Z"
        assert "DTSTART;TZID=Europe/Bratislava" in e and "DTEND;TZID=Europe/Bratislava" in e
        assert e["DTSTART;TZID=Europe/Bratislava"].startswith("202609")  # first teaching week
        assert {"UID", "DTSTAMP", "SUMMARY", "LOCATION"} <= set(e)
        assert re.match(r"^\S+ (prednáška|cvičenie|konzultácia) – ", e["SUMMARY"])
    summaries = {e["SUMMARY"].split(" ")[0] for e in events}
    assert summaries == {"ISI", "MSP", "UX", "SMART-IoT", "BProj"}
    assert len({e["UID"] for e in events}) == len(events)


def test_ics_uids_are_stable(make_client) -> None:
    def uids(now: str) -> list[str]:
        raw = make_client(now).get("/timetable.ics").content.decode("utf-8")
        return [e["UID"] for e in vevents(unfold(raw))]

    assert uids("2026-11-29T20:00:00") == uids("2026-11-25T08:00:00")


def test_timetable_json_occurrences(client) -> None:
    body = client.get("/timetable.json").json()
    assert body["timezone"] == "Europe/Bratislava" and len(body["slots"]) == 9
    week = body["week"]
    assert week["monday"] == "2026-11-30" and week["semester_week"] == 11
    lab = next(o for o in week["occurrences"] if o["slot_id"] == "SMART-IoT-C")
    assert lab["start"] == "2026-12-01T13:00:00+01:00" and lab["type"] == "lab"
    # semester week 14 does not exist -> no occurrences
    assert client.get("/timetable.json", params={"week": 3}).json()["week"]["occurrences"] == []
