"""Crawl the course sites once and print what was found.

cd backend
python -m app.scrapers.course_site            # all course_page sources
python -m app.scrapers.course_site src_ux     # one source
"""

import sys
from contextlib import closing

from app.core.config import get_settings
from app.scrapers.course_site import crawl_all
from app.storage.db import connect, init_db
from app.storage.repositories import sources as sources_repo


def main(argv: list[str]) -> int:
    settings = get_settings()
    init_db(settings.database_path)
    with closing(connect(settings.database_path)) as conn:
        sources_repo.ensure_course_pages(conn, settings.profile, settings.courses)
    for stats in crawl_all(settings, argv or None):
        print(
            f"{stats.source_id}: {stats.fetched} fetched, {stats.unchanged} unchanged,"
            f" {stats.failed} failed, {stats.pages} pages"
        )
        for error in stats.errors:
            print(f"  ! {error}")
    with closing(connect(settings.database_path)) as conn:
        for row in conn.execute("SELECT url, relevant, week, section FROM documents ORDER BY url"):
            week = f"week {row['week']:>2}" if row["week"] else "       "
            print(f"  {week}  {row['section'][:12]:12}  {row['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
