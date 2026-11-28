from datetime import date

from app.ai.deadlines import is_relative, parse_deadline
from app.ai.quotes import verify_quote

TEXT = "Zadanie 3 odovzdajte do 5.12. o 23:59 cez Moodle.\nSkúška bude 15. 1. 2027 o 9:00."


def test_exact_quote():
    check = verify_quote("Zadanie 3 odovzdajte do 5.12. o 23:59 cez Moodle.", TEXT)
    assert check.match == "exact"
    assert check.factor == 1.0
    assert check.span is not None


def test_quote_without_diacritics_is_normalized_match():
    assert verify_quote("Skuska bude 15. 1. 2027  o 9:00.", TEXT).match == "normalized"


def test_slightly_changed_quote_is_partial():
    assert verify_quote("Zadanie 3 odovzdajte do 5.12. o 23:59 cez Moodle prosím", TEXT).match == (
        "partial"
    )


def test_invented_quote_is_missing():
    check = verify_quote("Projekt odovzdajte do konca semestra.", TEXT)
    assert check.match == "missing"
    assert check.factor < 0.5


def test_empty_or_short_quote_is_missing():
    assert verify_quote(None, TEXT).match == "missing"
    assert verify_quote("Moodle", TEXT).match == "missing"


def test_parse_slovak_date_with_time():
    assert parse_deadline("15. 1. 2027 o 9:00") == "2027-01-15T09:00:00+01:00"


def test_parse_date_without_year_uses_reference_year():
    assert parse_deadline("5.12. o 23:59", date(2026, 11, 28)) == "2026-12-05T23:59:00+01:00"


def test_parse_date_without_year_rolls_over():
    assert parse_deadline("10.1.", date(2026, 11, 28)) == "2027-01-10T23:59:00+01:00"


def test_parse_iso_and_garbage():
    assert parse_deadline("2026-12-05T23:59") == "2026-12-05T23:59:00+01:00"
    assert parse_deadline("2026-12-05") == "2026-12-05T23:59:00+01:00"
    assert parse_deadline("čoskoro") is None
    assert parse_deadline("31.2.2026") is None


def test_summer_time_offset():
    assert parse_deadline("1.6.2027 10:00") == "2027-06-01T10:00:00+02:00"
    assert parse_deadline("2027-06-01T08:00:00Z") == "2027-06-01T10:00:00+02:00"


def test_central_europe_fallback_matches_rules():
    from datetime import datetime

    from app.ai.deadlines import _CentralEurope

    tz = _CentralEurope()
    assert datetime(2026, 12, 5, 12, tzinfo=tz).utcoffset().total_seconds() == 3600
    assert datetime(2026, 7, 5, 12, tzinfo=tz).utcoffset().total_seconds() == 7200
    # DST ends Sun 25 Oct 2026 at 03:00 local
    assert datetime(2026, 10, 25, 1, tzinfo=tz).utcoffset().total_seconds() == 7200
    assert datetime(2026, 10, 25, 4, tzinfo=tz).utcoffset().total_seconds() == 3600


def test_relative_deadlines():
    assert is_relative("do ďalšieho cvičenia")
    assert is_relative("Odovzdať na najbližšej prednáške")
    assert is_relative("do konca semestra")
    assert is_relative("by the next lab")
    assert is_relative("1. termín, 6. týždeň, max 10 bodov")
    assert is_relative("odovzdanie v 10. týždni")
    assert is_relative("due in week 6")
    assert not is_relative("5.12. o 23:59")
    assert not is_relative(None)
