"""Run serial PostgreSQL tests. --local-demo uses a separate up_core_test DB."""

import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def local_environment(database="up_core_test"):
    if not database.endswith("_test"):
        raise ValueError("Only dedicated *_test databases are allowed.")
    spec = importlib.util.spec_from_file_location(
        "up_local", ROOT / "backend/demo/local.py"
    )
    local = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(local)
    if not local.pg_running():
        raise RuntimeError("Start backend/demo/01-start.command before local checks.")
    from psycopg import sql
    from sqlalchemy.engine import make_url

    with local.connect("postgres") as connection:
        if not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (database,)
        ).fetchone():
            connection.execute(
                sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database))
            )
    env = local.environment()
    env["UP_TEST_DATABASE_URL"] = (
        make_url(env["UP_DATABASE_URL"])
        .set(database=database)
        .render_as_string(hide_password=False)
    )
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-demo", action="store_true")
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument(
        "--coverage-dir", type=Path, default=ROOT / ".local-demo/coverage"
    )
    args, pytest_args = parser.parse_known_args()
    os.nice(10)
    env = local_environment() if args.local_demo else dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "backend")
    from sqlalchemy.engine import make_url

    url = make_url(env.get("UP_TEST_DATABASE_URL", ""))
    if url.get_backend_name() != "postgresql" or not (url.database or "").endswith(
        "_test"
    ):
        raise RuntimeError(
            "Set UP_TEST_DATABASE_URL to a dedicated PostgreSQL *_test DB."
        )
    command = [
        sys.executable,
        "-m",
        "pytest",
        *(pytest_args or ["backend/tests", "-q"]),
    ]
    if args.coverage:
        args.coverage_dir.mkdir(parents=True, exist_ok=True)
        env["COVERAGE_FILE"] = str(args.coverage_dir.resolve() / ".coverage")
        command = [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--rcfile=backend/coverage.ini",
            "-m",
            "pytest",
            *(pytest_args or ["backend/tests", "-q"]),
        ]
    result = subprocess.call(command, cwd=ROOT, env=env)
    if not args.coverage:
        return result
    for output in [
        ["json", "-o", str(args.coverage_dir.resolve() / "coverage.json")],
        ["xml", "-o", str(args.coverage_dir.resolve() / "coverage.xml")],
        ["report"],
    ]:
        status = subprocess.call(
            [
                sys.executable,
                "-m",
                "coverage",
                *output,
                "--rcfile=backend/coverage.ini",
            ],
            cwd=ROOT,
            env=env,
        )
        result = result or status
    return result


if __name__ == "__main__":
    sys.exit(main())
