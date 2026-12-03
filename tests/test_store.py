"""Index schema migrations (PRAGMA user_version)."""
import sqlite3

import pytest
from codebase_tutor import SCHEMA_VERSION
from codebase_tutor.store import LATEST_SCHEMA, SchemaError, Store


def columns(db, table):
    return {r[1] for r in db.execute(f"PRAGMA table_info({table})")}


def test_new_index_is_at_latest_version(tmp_path):
    store = Store(tmp_path / "index.db")
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == LATEST_SCHEMA == SCHEMA_VERSION
    assert "rtype" in columns(store.db, "calls")
    assert store.get_meta("schema_version") == str(LATEST_SCHEMA)


def test_pre_versioning_index_is_upgraded_in_place(tmp_path):
    path = tmp_path / "index.db"
    old = sqlite3.connect(path)
    # A v0.3 index: calls table without rtype, user_version never set, with data
    old.executescript("""
        CREATE TABLE calls(id INTEGER PRIMARY KEY, file TEXT, line INTEGER, caller TEXT, expr TEXT, name TEXT,
                           receiver TEXT, resolved_id INTEGER, resolution TEXT, external TEXT);
        INSERT INTO calls(file, line, name) VALUES ('a.py', 3, 'run');
    """)
    old.commit()
    old.close()

    store = Store(path)
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == LATEST_SCHEMA
    assert "rtype" in columns(store.db, "calls")
    assert store.db.execute("SELECT name FROM calls").fetchone()[0] == "run"  # data kept


def test_reopening_is_idempotent(tmp_path):
    Store(tmp_path / "index.db").db.close()
    store = Store(tmp_path / "index.db")
    assert store.db.execute("PRAGMA user_version").fetchone()[0] == LATEST_SCHEMA


def test_index_from_a_newer_version_is_refused(tmp_path):
    path = tmp_path / "index.db"
    db = sqlite3.connect(path)
    db.execute(f"PRAGMA user_version = {LATEST_SCHEMA + 1}")
    db.commit()
    db.close()
    with pytest.raises(SchemaError, match="newer than this Codebase Tutor"):
        Store(path)
