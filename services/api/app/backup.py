"""Consistent local SQLite/private-file backups and non-destructive restore drills."""

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
from uuid import uuid4

from sqlalchemy.engine import make_url

from .config import settings
from .storage import storage


def safe_path(root, key):
    result = (root / key).resolve()
    if not result.is_relative_to(root.resolve()) or result == root.resolve():
        raise ValueError("Backup contains an invalid private storage path")
    return result


def references(connection):
    rows = connection.execute(
        "SELECT storage_key, sha256 FROM storage_assets WHERE status='validated'"
    ).fetchall()
    rows += connection.execute(
        "SELECT weights_key, weights_sha256 FROM model_versions WHERE weights_key IS NOT NULL"
    ).fetchall()
    rows += connection.execute("SELECT storage_key, sha256 FROM reports").fetchall()
    return dict(rows)


def create_backup(destination):
    cfg = settings()
    url = make_url(cfg.database_url)
    if url.get_backend_name() != "sqlite" or cfg.storage_backend != "local":
        raise ValueError(
            "This command supports local SQLite/private files; use database-native PostgreSQL and object-store backups for Compose"
        )
    destination = destination.resolve()
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    database = destination / "local.db"
    with sqlite3.connect(Path(url.database).resolve()) as source, sqlite3.connect(database) as target:
        source.backup(target)
    with sqlite3.connect(database) as target:
        assets = references(target)
    manifest = {
        "format": "neurostroke-local-backup-v1",
        "created_at": datetime.now(UTC).isoformat(),
        "database_sha256": hashlib.sha256(database.read_bytes()).hexdigest(),
        "files": {},
    }
    for key, digest in sorted(assets.items()):
        content = storage.get(key)
        if not digest or hashlib.sha256(content).hexdigest() != digest:
            raise ValueError("A referenced private artifact failed checksum verification")
        path = safe_path(destination / "assets", key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        manifest["files"][key] = {"sha256": digest, "bytes": len(content)}
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    verify_backup(destination)
    return destination


def verify_backup(folder):
    folder = folder.resolve()
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != "neurostroke-local-backup-v1":
        raise ValueError("Unsupported backup format")
    database = folder / "local.db"
    if hashlib.sha256(database.read_bytes()).hexdigest() != manifest["database_sha256"]:
        raise ValueError("Backup database checksum mismatch")
    with sqlite3.connect(database) as connection:
        if (
            connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or connection.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Backup database integrity check failed")
        required = references(connection)
    if required != {key: item["sha256"] for key, item in manifest["files"].items()}:
        raise ValueError("Backup manifest does not cover exactly the database's private artifacts")
    for key, item in manifest["files"].items():
        content = safe_path(folder / "assets", key).read_bytes()
        if len(content) != item["bytes"] or hashlib.sha256(content).hexdigest() != item["sha256"]:
            raise ValueError("Backup artifact checksum mismatch")
    return {"verified": True, "artifacts": len(required), "database_integrity": "ok"}


def restore_to_new_directory(backup_folder, destination):
    result = verify_backup(backup_folder)
    destination = destination.resolve()
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    shutil.copy2(backup_folder / "local.db", destination / "local.db")
    manifest = json.loads((backup_folder / "manifest.json").read_text(encoding="utf-8"))
    for key in manifest["files"]:
        path = safe_path(destination / "assets", key)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(safe_path(backup_folder / "assets", key), path)
    shutil.copy2(backup_folder / "manifest.json", destination / "manifest.json")
    verify_backup(destination)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["create", "verify", "restore-drill"])
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--destination", type=Path)
    args = parser.parse_args()
    try:
        if args.operation == "create":
            destination = args.destination or settings().storage_root.resolve().parent / "backups" / (
                datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
            )
            print(create_backup(destination))
        elif not args.backup:
            parser.error("--backup is required")
        elif args.operation == "verify":
            print(json.dumps(verify_backup(args.backup)))
        elif not args.destination:
            parser.error("--destination must name a new, empty restore directory")
        else:
            print(json.dumps(restore_to_new_directory(args.backup, args.destination)))
    except (ValueError, OSError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
