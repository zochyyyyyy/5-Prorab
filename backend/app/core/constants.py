"""Values that do not change per environment. Everything configurable lives in config.py."""

API_VERSION = "0.2.0"
TIMEZONE = "Europe/Bratislava"
USER_AGENT = "EasySchoolHackathonBot/0.1 (DT IT Hackathon 2026, team Prorab)"

# course site crawling
CRAWL_MAX_PAGES = 40
CRAWL_MAX_DEPTH = 3
FETCH_TIMEOUT_S = 15
FETCH_MAX_BYTES = 2_000_000
FETCH_MAX_REDIRECTS = 3
DEFAULT_REQUEST_DELAY_S = 10  # the faculty's robots.txt crawl delay

# sync
EXTRACT_WORKERS = 4
MISSING_SYNCS_BEFORE_REMOVAL = 2

CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8080"]
