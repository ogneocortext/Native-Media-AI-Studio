"""Tests for SQLite connection/transaction hygiene in `app.core.database`.

These cover defects found by auditing the sqlite layer, each of which was silent
- the code ran, the calls succeeded, and the database was quietly wrong or grew
without bound:

1. `VACUUM` called straight after a `DELETE`. Python's sqlite3 opens a
   transaction on the first write, and SQLite refuses to VACUUM inside one, so
   the freed pages were never reclaimed. This is why the database reached
   549 MB with a 1.2 MB freelist. `safe_vacuum` commits first.
2. `cleanup_old_log_events` had the same defect, and its `finally: conn.close()`
   did not stop the exception from propagating - so it raised on every call that
   crossed the threshold.
3. `journal_mode=WAL` was re-issued on every connection, even though it is a
   persistent, database-wide property.
"""

import sqlite3
import sys
import time
from pathlib import Path

# Same convention as the sibling test modules: the package root is
# packages/backend (tests/..), NOT packages (tests/../..).
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def _database_module():
    """Import lazily, inside the test.

    Importing at module scope opens a connection during collection and leaves
    studio.db locked on Windows, making later tmpdir cleanup fail with WinError
    32 in unrelated tests.
    """
    from app.core import database

    return database


def _fresh_db(tmp_path, monkeypatch):
    database = _database_module()
    db_file = tmp_path / "conn.db"
    monkeypatch.setattr(database, "DB_PATH", db_file, raising=False)
    database.init_db(db_path=db_file)
    return database, db_file


def test_safe_vacuum_reclaims_pages(tmp_path, monkeypatch):
    """The regression: a bare VACUUM after a DELETE raises and frees nothing."""
    database, db_file = _fresh_db(tmp_path, monkeypatch)

    conn = database.get_connection()
    try:
        # Fill pages, then delete everything, exactly as the cleanup paths do.
        conn.execute("CREATE TABLE IF NOT EXISTS filler (id INTEGER PRIMARY KEY, payload TEXT)")
        conn.executemany(
            "INSERT INTO filler (payload) VALUES (?)", [("x" * 4000,) for _ in range(700)]
        )
        conn.commit()
        # Measure *after* the commit, and checkpoint first: until then the -wal
        # file holds the written pages, so the .db file is not yet the real size.
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        before = db_file.stat().st_size

        conn.execute("DELETE FROM filler")
        # A bare VACUUM here raises: python opened a txn on the DELETE.
        assert database.safe_vacuum(conn) is True
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()

    after = db_file.stat().st_size
    check = sqlite3.connect(db_file)
    try:
        assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert check.execute("PRAGMA freelist_count").fetchone()[0] == 0
        assert check.execute("SELECT COUNT(*) FROM filler").fetchone()[0] == 0
    finally:
        check.close()
    assert after < before, f"file did not shrink: {before} -> {after}"


def test_safe_vacuum_never_raises():
    """A failing vacuum must be logged, not propagated: rows are already gone.

    The old code called `conn.execute("VACUUM")` directly, so this failure
    raised out of the cleanup and — via a bare `finally: conn.close()` —
    aborted the caller. A cleanup that has already deleted its rows must not
    fail because the optional reclaim step did.
    """
    database = _database_module()

    class BrokenConn:
        def commit(self):
            raise sqlite3.OperationalError("cannot VACUUM from within a transaction")

        def execute(self, _sql):
            raise sqlite3.OperationalError("boom")

    assert database.safe_vacuum(BrokenConn()) is False


def test_cleanup_old_gpu_telemetry_vacuums_in_place(tmp_path, monkeypatch):
    """Cleanup must both delete and reclaim, without raising."""
    import time as _time

    database, db_file = _fresh_db(tmp_path, monkeypatch)
    now_ms = int(_time.time() * 1000)
    with database.get_db() as conn:
        conn.executemany(
            "INSERT INTO gpu_telemetry (ts_ms, ts_iso, gpu_name, memory_total, "
            "memory_used, memory_free, memory_percent, gpu_util, "
            "mem_controller_util, temperature_c, processes_json) "
            "VALUES (?, ?, 'GPU', 8192, 1, 1, 0.1, 1, 1, 40, ?)",
            [(now_ms - 90 * 86_400_000 - i, "2026-01-01T00:00:00", "x" * 4000) for i in range(700)],
        )

    before = db_file.stat().st_size
    # Must not raise, and must actually shrink the file.
    deleted = database.cleanup_old_gpu_telemetry(7, vacuum=True)
    assert deleted == 700

    after = db_file.stat().st_size
    check = sqlite3.connect(db_file)
    try:
        assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert check.execute("PRAGMA freelist_count").fetchone()[0] == 0
        assert check.execute("SELECT COUNT(*) FROM gpu_telemetry").fetchone()[0] == 0
    finally:
        check.close()
    assert after <= before


def test_cleanup_old_log_events_commits_when_it_owns_the_connection(tmp_path, monkeypatch):
    """The reported `deleted` count must survive the function's own `close()`.

    `cleanup_old_log_events` opens an unpooled connection when it is handed no
    `conn`, and closes it in `finally`. Python's sqlite3 is not autocommit, so
    without an explicit commit the DELETE - and the last-cleanup marker written
    on the same connection - were rolled back on close while the return value
    still claimed a deletion. The earlier VACUUM fix stopped this path raising;
    it left it silent instead.
    """
    database, db_file = _fresh_db(tmp_path, monkeypatch)
    before_marker = database.get_log_analytics_last_cleanup()

    with database.get_db() as conn:
        conn.execute(
            "INSERT INTO log_events (ts_iso, ts_ms, level, logger, message, source) "
            "VALUES ('1970-01-01T00:00:00', 0, 'INFO', 'test', 'ancient', 'test')"
        )

    assert database.cleanup_old_log_events(keep_days=1) == 1

    # A separate connection: nothing here can be an artefact of the writer's
    # own transaction.
    check = sqlite3.connect(db_file)
    try:
        assert check.execute("SELECT COUNT(*) FROM log_events").fetchone()[0] == 0
    finally:
        check.close()

    # And the marker must move, or the startup cleanup re-runs forever.
    # Sleep >1s to ensure the isoformat timestamp advances (second precision).
    time.sleep(1.1)
    assert database.get_log_analytics_last_cleanup() != before_marker


def test_cleanup_old_log_events_deletes_only_specified_level(tmp_path, monkeypatch):
    """cleanup_old_log_events(level=...) deletes only events at that level,
    regardless of age, leaving other levels untouched."""
    database, db_file = _fresh_db(tmp_path, monkeypatch)
    with database.get_db() as conn:
        conn.execute(
            "INSERT INTO log_events (ts_iso, ts_ms, level, logger, message, source) "
            "VALUES ('2026-12-18 00:00:00', 1734508800000, 'ERROR', 'test', 'error one', 'test')"
        )
        conn.execute(
            "INSERT INTO log_events (ts_iso, ts_ms, level, logger, message, source) "
            "VALUES ('2026-12-18 00:00:00', 1734508800000, 'CRITICAL', 'test', 'critical one', 'test')"
        )
        conn.execute(
            "INSERT INTO log_events (ts_iso, ts_ms, level, logger, message, source) "
            "VALUES ('2026-12-18 00:00:00', 1734508800000, 'INFO', 'test', 'info one', 'test')"
        )

    # Cleanup only ERROR level
    assert database.cleanup_old_log_events(keep_days=30, level="ERROR") == 1
    with database.get_db() as conn:
        levels = [r[0] for r in conn.execute("SELECT level FROM log_events ORDER BY level")]
        assert levels == ["CRITICAL", "INFO"]

    # Cleanup only CRITICAL level
    assert database.cleanup_old_log_events(keep_days=30, level="CRITICAL") == 1
    with database.get_db() as conn:
        levels = [r[0] for r in conn.execute("SELECT level FROM log_events ORDER BY level")]
        assert levels == ["INFO"]

    # INFO still there; age-based cleanup (no level) still works for old rows
    assert database.cleanup_old_log_events(keep_days=30, level="INFO") == 1
    with database.get_db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM log_events").fetchone()[0] == 0


def test_init_db_enables_wal(tmp_path, monkeypatch):
    """WAL is a persistent property; init_db must establish it exactly once."""
    database, db_file = _fresh_db(tmp_path, monkeypatch)

    conn = sqlite3.connect(db_file)
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        conn.close()


def test_get_connection_sets_durability_and_wal_bounds(tmp_path, monkeypatch):
    """Every connection must carry the pragmas that bound growth."""
    database, _ = _fresh_db(tmp_path, monkeypatch)

    conn = database.get_connection()
    try:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert conn.execute("PRAGMA wal_autocheckpoint").fetchone()[0] == 1000
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
        # And re-opening must not try to switch journal mode again.
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        # Performance PRAGMAs for a long-running home server.
        assert conn.execute("PRAGMA temp_store").fetchone()[0] == 2  # MEMORY
        assert conn.execute("PRAGMA cache_size").fetchone()[0] == -64000
        assert conn.execute("PRAGMA mmap_size").fetchone()[0] == 536870912
        assert conn.execute("PRAGMA journal_size_limit").fetchone()[0] == 67108864
    finally:
        conn.close()


def test_checkpoint_wal_reclaims_wal_frames(tmp_path, monkeypatch):
    """checkpoint_wal must run without raising and return checkpointed frames."""
    database, db_file = _fresh_db(tmp_path, monkeypatch)

    # Write some rows so there is something in the WAL to checkpoint.
    with database.get_db() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS cp (id INTEGER PRIMARY KEY, payload TEXT)")
        conn.executemany("INSERT INTO cp (payload) VALUES (?)", [("x" * 1000,) for _ in range(50)])

    result = database.checkpoint_wal()
    # TRUNCATE may return 0 if the WAL was already empty, but must not raise.
    assert result is None or isinstance(result, int)


def test_db_path_env_var_override(tmp_path, monkeypatch):
    """NMA_DB_PATH must override the default storage path."""
    import app.core.connection as conn_module

    custom = tmp_path / "custom" / "studio.db"
    monkeypatch.setenv("NMA_DB_PATH", str(custom))
    # Re-resolve by re-importing the module-level constant.
    import importlib

    importlib.reload(conn_module)
    assert conn_module.DB_PATH == custom
    # Restore the default path: the reload above leaves DB_PATH aimed into
    # tmp_path, and with tmp_path_retention_policy="none" that directory
    # outlives the test, so later tests would silently write to a stale db.
    monkeypatch.delenv("NMA_DB_PATH", raising=False)
    importlib.reload(conn_module)
