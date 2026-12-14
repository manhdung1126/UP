"""Consistent UP logical backup and restore rehearsal, without external pg tools.

Exports every UP table with PostgreSQL binary COPY under one repeatable-read
snapshot. Rehearsal restores into a NEW random *_test database, migrates it,
compares schema/row counts/binary hashes, and drops only that temporary database.
This app-specific format does not back up cluster roles or external secrets.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

import psycopg
from app.models import Base
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
FORMAT = "up-copy-backup-v1"
TABLES = [table.name for table in Base.metadata.sorted_tables] + ["alembic_version"]


def connect(url, database=None):
    value = make_url(url)
    if value.get_backend_name() != "postgresql":
        raise ValueError("PostgreSQL URL required.")
    return psycopg.connect(
        host=value.host,
        port=value.port or 5432,
        user=value.username,
        password=value.password,
        dbname=database or value.database,
        options="-c timezone=UTC",
        autocommit=True,
    )


def connection_url(args):
    if args.local_demo:
        from demo.local import environment

        return environment()["UP_DATABASE_URL"]
    if args.compose_env:
        from sqlalchemy.engine import URL

        values = dict(
            line.split("=", 1)
            for line in args.compose_env.read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
        return URL.create(
            "postgresql+psycopg",
            username="up",
            password=values["UP_DB_PASSWORD"],
            host="127.0.0.1",
            port=int(values.get("UP_DB_PORT", 55432)),
            database=values.get("UP_DB_NAME", "up"),
        ).render_as_string(hide_password=False)
    url = os.environ.get("UP_DATABASE_URL")
    if not url:
        raise ValueError("Set UP_DATABASE_URL or use --local-demo / --compose-env.")
    return url


def schema(connection):
    actual = {
        r[0]
        for r in connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public'"
        )
    }
    if actual != set(TABLES):
        raise ValueError(
            "Unexpected/missing public tables; this backup supports only the current migrated UP schema."
        )
    result = {}
    for table in TABLES:
        columns = connection.execute(
            """
            SELECT a.attname, format_type(a.atttypid,a.atttypmod), a.attnotnull
            FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relname=%s AND a.attnum>0 AND NOT a.attisdropped
            ORDER BY a.attname
        """,
            (table,),
        ).fetchall()
        constraints = connection.execute(
            """
            SELECT pg_get_constraintdef(co.oid)
            FROM pg_constraint co JOIN pg_class c ON c.oid=co.conrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relname=%s ORDER BY 1
        """,
            (table,),
        ).fetchall()
        result[table] = {
            "columns": [list(r) for r in columns],
            "constraints": [r[0] for r in constraints],
        }
    return result


def export_command(table, columns):
    # Explicit sorted columns make migration-time physical column order irrelevant.
    order = (
        [c.name for c in Base.metadata.tables[table].primary_key.columns]
        if table != "alembic_version"
        else ["version_num"]
    )
    return sql.SQL(
        "COPY (SELECT {} FROM public.{} ORDER BY {}) TO STDOUT (FORMAT BINARY)"
    ).format(
        sql.SQL(",").join(map(sql.Identifier, columns)),
        sql.Identifier(table),
        sql.SQL(",").join(map(sql.Identifier, order)),
    )


def table_digest(connection, table, columns, sink=None):
    digest, size = hashlib.sha256(), 0
    with connection.cursor().copy(export_command(table, columns)) as stream:
        for block in stream:
            digest.update(block)
            size += len(block)
            if sink is not None:
                sink.write(block)
    count = connection.execute(
        sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(table))
    ).fetchone()[0]
    return {"rows": count, "bytes": size, "sha256": digest.hexdigest()}


def private_file(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return os.fdopen(descriptor, "wb")


def backup(url, output):
    if output.suffix != ".zip":
        raise ValueError("Use an explicit .zip archive path.")
    if (
        output.exists()
        or output.with_suffix(output.suffix + ".partial").exists()
        or Path(str(output) + ".sha256").exists()
    ):
        raise ValueError(
            "Backup already exists; choose a new name. Existing data is never overwritten."
        )
    started = time.monotonic()
    partial = output.with_suffix(output.suffix + ".partial")
    with private_file(partial) as target, connect(url) as connection:
        connection.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        layout = schema(connection)
        version = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()[0]
        major = int(connection.info.server_version / 10000)
        manifest = {
            "format": FORMAT,
            "createdAt": datetime.now(UTC).isoformat(),
            "postgresMajor": major,
            "schemaVersion": version,
            "schema": layout,
            "tables": {},
            "encrypted": False,
        }
        with ZipFile(
            target, "w", compression=ZIP_DEFLATED, compresslevel=1, allowZip64=True
        ) as archive:
            for table in TABLES:
                columns = [r[0] for r in layout[table]["columns"]]
                with archive.open(table + ".copy", "w", force_zip64=True) as sink:
                    manifest["tables"][table] = table_digest(
                        connection, table, columns, sink
                    )
            archive.writestr(
                "manifest.json", json.dumps(manifest, sort_keys=True, indent=2)
            )
        connection.execute("ROLLBACK")
    # Publish without replacement even if another process creates output after
    # preflight. rename() can silently overwrite that file on macOS/Linux.
    os.link(partial, output)
    partial.unlink()
    checksum = hashlib.sha256(output.read_bytes()).hexdigest()
    with private_file(Path(str(output) + ".sha256")) as sidecar:
        sidecar.write((checksum + "\n").encode())
    return {
        "status": "PASS",
        "operation": "backup",
        "format": FORMAT,
        "schemaVersion": version,
        "postgresMajor": major,
        "tables": len(TABLES),
        "rows": sum(r["rows"] for r in manifest["tables"].values()),
        "archiveBytes": output.stat().st_size,
        "sha256": checksum,
        "snapshot": "REPEATABLE READ READ ONLY; one transaction for all tables",
        "seconds": round(time.monotonic() - started, 3),
    }


def inspect_archive(path):
    expected = Path(str(path) + ".sha256").read_text().strip()
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected != actual:
        raise ValueError("Backup checksum mismatch. No restore database was created.")
    with ZipFile(path) as archive:
        if set(archive.namelist()) != {t + ".copy" for t in TABLES} | {"manifest.json"}:
            raise ValueError("Unexpected backup members.")
        if sum(i.file_size for i in archive.infolist()) > 256 * 1024 * 1024:
            raise ValueError("Archive exceeds the 256 MiB local rehearsal budget.")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["format"] != FORMAT or set(manifest["tables"]) != set(TABLES):
            raise ValueError("Unknown/incomplete UP backup format.")
        for table in TABLES:
            digest, count = hashlib.sha256(), 0
            with archive.open(table + ".copy") as stream:
                for block in iter(lambda: stream.read(65536), b""):
                    digest.update(block)
                    count += len(block)
            if (
                digest.hexdigest() != manifest["tables"][table]["sha256"]
                or count != manifest["tables"][table]["bytes"]
            ):
                raise ValueError("Backup table checksum mismatch.")
    return manifest


def rehearse(url, archive_path, target_database=None):
    started = time.monotonic()
    manifest = inspect_archive(archive_path)  # Preflight before ANY database mutation.
    if target_database is not None and not re.fullmatch(
        r"up_recovered_[a-z0-9_]{1,45}", target_database
    ):
        raise ValueError(
            "Retained restore requires a NEW up_recovered_* database name."
        )
    database = target_database or "up_restore_" + secrets.token_hex(6) + "_test"
    succeeded = False
    revoked_sessions = 0
    target_url = (
        make_url(url).set(database=database).render_as_string(hide_password=False)
    )
    with connect(url, "postgres") as admin:
        if int(admin.info.server_version / 10000) != manifest["postgresMajor"]:
            raise ValueError(
                "Binary COPY rehearsal requires the same PostgreSQL major version."
            )
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                sql.Identifier(database)
            )
        )
        try:
            # Only the newly created database receives schema/data writes.
            env = {
                **os.environ,
                "PYTHONPATH": str(ROOT / "backend"),
                "UP_DATABASE_URL": target_url,
            }
            run = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "alembic",
                    "-c",
                    "backend/alembic.ini",
                    "upgrade",
                    "head",
                ],
                cwd=ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )
            if run.returncode:
                raise RuntimeError("Migration of the isolated restore database failed.")
            with connect(target_url) as target, ZipFile(archive_path) as archive:
                layout = schema(target)
                if layout != manifest["schema"]:
                    raise ValueError(
                        "Restored migration schema differs from backup; use matching release code."
                    )
                version = target.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()[0]
                if version != manifest["schemaVersion"]:
                    raise ValueError("Backup requires a different schema version.")
                target.execute("BEGIN")
                target.execute("DELETE FROM alembic_version")
                for table in TABLES:
                    columns = [r[0] for r in layout[table]["columns"]]
                    command = sql.SQL(
                        "COPY public.{} ({}) FROM STDIN (FORMAT BINARY)"
                    ).format(
                        sql.Identifier(table),
                        sql.SQL(",").join(map(sql.Identifier, columns)),
                    )
                    with (
                        archive.open(table + ".copy") as source,
                        target.cursor().copy(command) as stream,
                    ):
                        for block in iter(lambda: source.read(65536), b""):
                            stream.write(block)
                target.execute("COMMIT")
                actual = {
                    table: table_digest(
                        target, table, [r[0] for r in layout[table]["columns"]]
                    )
                    for table in TABLES
                }
                if actual != manifest["tables"]:
                    raise ValueError(
                        "Restored table counts or binary checksums differ."
                    )
                if target_database:
                    # A backup must not resurrect sessions that were revoked later.
                    revoked_sessions = target.execute(
                        "UPDATE refresh_tokens SET revoked_at=now() WHERE revoked_at IS NULL"
                    ).rowcount
            succeeded = True
            return {
                "status": "PASS",
                "operation": "restore" if target_database else "restore-rehearsal",
                "format": FORMAT,
                "schemaVersion": version,
                "tables": len(actual),
                "rows": sum(t["rows"] for t in actual.values()),
                "allTableHashesMatch": True,
                "hashVerificationPhase": "Before invalidating restored sessions"
                if target_database
                else "Unmodified restored data",
                "restoredSessionsRevoked": revoked_sessions,
                "requiresFreshLogin": bool(target_database),
                "sourceDatabaseUnmodified": True,
                "target": database
                if target_database
                else "New random *_test database; removed after verification",
                "seconds": round(time.monotonic() - started, 3),
            }
        finally:
            if not (target_database and succeeded):
                admin.execute(
                    sql.SQL("DROP DATABASE {}").format(sql.Identifier(database))
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["backup", "rehearse", "restore"])
    parser.add_argument("--local-demo", action="store_true")
    parser.add_argument("--compose-env", type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--database", help="NEW up_recovered_* database for restore only"
    )
    args = parser.parse_args()
    os.nice(10)
    if args.local_demo and args.compose_env:
        parser.error("Choose one connection source.")
    if (args.operation == "restore") != bool(args.database):
        parser.error(
            "restore requires --database; other operations must not name a target"
        )
    url = connection_url(args)
    result = (
        backup(url, args.archive)
        if args.operation == "backup"
        else rehearse(url, args.archive, args.database)
    )
    rendered = json.dumps(result, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered)
    print(rendered, end="")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, psycopg.Error, OSError, BadZipFile) as error:
        # Driver errors may contain SQL/connection details. Print no raw diagnostics.
        print(
            f"Recovery stopped safely ({type(error).__name__}). No existing database is a restore target.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
