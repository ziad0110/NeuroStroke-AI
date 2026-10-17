import os
import sqlite3
import subprocess
import sys


def run_alembic(env, *args):
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args], env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_migration_backfill_and_downgrade_upgrade_on_isolated_database(tmp_path):
    database = tmp_path / "migration.db"
    env = {**os.environ, "DATABASE_URL": "sqlite:///" + database.as_posix(), "DEMO_MODE": "false"}
    run_alembic(env, "upgrade", "2ddd8d0ca423")
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO projects (id,code,name,is_demo,created_at) VALUES ('project','MIGRATION','Migration fixture',0,'2026-10-17')"
        )
        for ident in ("first", "second"):
            connection.execute(
                "INSERT INTO studies (id,study_code,subject_code,is_demo,qc_status,archived,project_id,created_at) VALUES (?,?,?,0,'pending',0,'project','2026-10-17')",
                (ident, ident, "ONE-SUBJECT"),
            )
        for version in ("v1", "v2"):
            connection.execute(
                "INSERT INTO model_versions (id,name,version,adapter,required_sequences,preprocessing,project_id,created_at) VALUES (?, 'Family', ?, 'mock', '[]','{}','project','2026-10-17')",
                (version, version),
            )
    run_alembic(env, "upgrade", "head")

    def assert_backfill():
        with sqlite3.connect(database) as connection:
            assert connection.execute("SELECT count(*) FROM subjects").fetchone()[0] == 1
            assert connection.execute("SELECT count(DISTINCT subject_id) FROM studies").fetchone()[0] == 1
            assert connection.execute("SELECT count(*) FROM model_definitions").fetchone()[0] == 1
            assert not connection.execute("PRAGMA foreign_key_check").fetchall()

    assert_backfill()
    run_alembic(env, "downgrade", "2ed94539956e")
    run_alembic(env, "upgrade", "head")
    assert_backfill()
    run_alembic(env, "check")
    run_alembic(env, "downgrade", "base")
    with sqlite3.connect(database) as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name != 'alembic_version'"
            ).fetchone()[0]
            == 0
        )


def test_postgresql_migration_sql_compiles_without_connecting():
    env = {**os.environ, "DATABASE_URL": "postgresql+psycopg://migration:unused@localhost/compile_only"}
    sql = run_alembic(env, "upgrade", "head", "--sql")
    assert "CREATE TABLE annotation_versions" in sql
    assert "fk_prediction_study_mask" in sql and "uq_live_study_job" in sql
    assert "UPDATE studies SET subject_id" in sql
    assert "compile_only" not in sql  # Connection credentials are not part of generated DDL.
