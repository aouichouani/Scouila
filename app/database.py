import sqlite3
from pathlib import Path
from typing import Any, Iterator

from fastapi import HTTPException

from .config import settings

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def connecter() -> sqlite3.Connection:
    chemin = Path(settings.database_path)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(chemin, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    conn = connecter()
    try:
        yield conn
    finally:
        conn.close()


def obtenir(conn: sqlite3.Connection, sql: str, params: tuple = (), message: str = "Ressource introuvable") -> dict[str, Any]:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=message)
    return dict(row)


def lister(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def initialiser_db() -> None:
    from .security import hacher_mot_de_passe

    conn = connecter()
    try:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        existe = conn.execute("SELECT id FROM admins WHERE email = ?", (settings.admin_email,)).fetchone()
        if existe is None:
            conn.execute(
                "INSERT INTO admins (nom, email, mot_de_passe_hash) VALUES (?, ?, ?)",
                (settings.admin_nom, settings.admin_email, hacher_mot_de_passe(settings.admin_password)),
            )
        conn.commit()
    finally:
        conn.close()
