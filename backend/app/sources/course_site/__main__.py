"""Crawl the course sites once and print what was found.

cd backend
python -m app.sources.course_site            # all course_page sources
python -m app.sources.course_site src_ux     # one source
"""

import sys
from contextlib import closing

from app.config import load_settings
from app.sources.course_site import crawl_all
from app.store import repos
from app.store.db import connect, init_db


def main(argv: list[str]) -> int:
    settings = load_settings()
    init_db(settings.database_path)
    with closing(connect(settings.database_path)) as conn:
        repos.ensure_course_sources(conn, settings.profile, list(settings.courses))
    for stats in crawl_all(settings, argv or None):
        print(
            f"{stats.source_id}: {stats.fetched} fetched, {stats.unchanged} unchanged,"
            f" {stats.failed} failed, {stats.relevant} relevant"
        )
        for error in stats.errors:
            print(f"  ! {error}")
    with closing(connect(settings.database_path)) as conn:
        for row in conn.execute("SELECT source_id, url, relevant FROM documents ORDER BY url"):
            print(f"  {'*' if row['relevant'] else ' '} {row['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
