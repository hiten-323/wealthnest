"""Database backup. SQLite uses the sqlite3 backup API. Postgres uses pg_dump when it is installed."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine.url import make_url

from setu.monitoring.alerts import Alert, AlertHook
from setu.timeutil import IST


def backup_database(database_url: str, dest: Path, hook: AlertHook | None = None) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).strftime("%Y%m%dT%H%M%S")
    url = make_url(database_url)
    if url.drivername.startswith("sqlite"):
        source = _sqlite_path(url)
        if source is None or not source.exists():
            return {"status": "sqlite_missing", "path": None}
        target = dest / f"{source.stem}-{stamp}.db"
        _sqlite_backup(source, target)
        return {"status": "ok", "kind": "sqlite_copy", "path": str(target)}
    if url.drivername.startswith("postgres"):
        if shutil.which("pg_dump") is None:
            _alert(hook, "pg_dump_not_installed")
            return {"status": "pg_dump_not_installed", "path": None}
        target = dest / f"setu-{stamp}.dump"
        env = os.environ.copy()
        if url.password:
            env["PGPASSWORD"] = url.password
        command = [
            "pg_dump",
            "-h",
            url.host or "localhost",
            "-p",
            str(url.port or 5432),
            "-U",
            url.username or "",
            "-d",
            url.database or "",
            "-Fc",
            "-f",
            str(target),
        ]
        proc = subprocess.run(command, env=env, capture_output=True, text=True)
        if proc.returncode != 0:
            _alert(hook, "pg_dump_failed")
            return {"status": "pg_dump_failed", "path": None}
        return {"status": "ok", "kind": "pg_dump", "path": str(target)}
    _alert(hook, "backup_unsupported")
    return {"status": "unsupported", "path": None}


def _alert(hook: AlertHook | None, body: str) -> None:
    if hook is not None:
        hook.send(Alert("error", "database backup", body))


def _sqlite_path(url) -> Path | None:
    raw = url.database
    if not raw or raw == ":memory:":
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = Path.cwd() / path
    return path


def _sqlite_backup(source: Path, target: Path) -> None:
    src = sqlite3.connect(source)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
