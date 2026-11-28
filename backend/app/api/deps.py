import sqlite3
from collections.abc import Iterator

from fastapi import Request

from app.core.config import Settings
from app.storage.db import connect


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = connect(request.app.state.settings.database_path)
    try:
        yield conn
    finally:
        conn.close()
