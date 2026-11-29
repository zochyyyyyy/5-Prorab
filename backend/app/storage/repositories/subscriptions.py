import sqlite3


def courses(conn: sqlite3.Connection, user_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT course_code FROM subscriptions WHERE user_id = ? ORDER BY course_code", (user_id,)
    )
    return [r["course_code"] for r in rows]


def replace(conn: sqlite3.Connection, user_id: int, codes: list[str]) -> None:
    conn.execute("DELETE FROM subscriptions WHERE user_id = ?", (user_id,))
    conn.executemany(
        "INSERT INTO subscriptions (user_id, course_code) VALUES (?, ?)",
        [(user_id, c) for c in dict.fromkeys(codes)],
    )
