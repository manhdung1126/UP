"""Offline AI browser acceptance on a NEW temporary *_test database, one worker."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from psycopg import sql
from recovery import connect
from sqlalchemy.engine import make_url

sys.path.insert(0, str(Path(__file__).resolve().parent / "tests"))
from local_api_fixture import ROOT, serve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-demo", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    os.nice(10)
    if args.local_demo:
        from demo.local import environment

        source = environment()["UP_DATABASE_URL"]
    else:
        source = os.environ["UP_TEST_DATABASE_URL"]
        if not (make_url(source).database or "").endswith("_test"):
            raise RuntimeError("A dedicated *_test database URL is required")
    database = "up_ai_browser_" + uuid4().hex[:8] + "_test"
    url = make_url(source).set(database=database).render_as_string(hide_password=False)
    args.output.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix="up-ai-check-") as scratch,
        connect(source, "postgres") as admin,
    ):
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                sql.Identifier(database)
            )
        )
        try:
            env = {
                **os.environ,
                "UP_DATABASE_URL": url,
                "PYTHONPATH": str(ROOT / "backend"),
            }
            for command in [
                [
                    sys.executable,
                    "-m",
                    "alembic",
                    "-c",
                    "backend/alembic.ini",
                    "upgrade",
                    "head",
                ],
                [sys.executable, "-m", "app.seed"],
            ]:
                run = subprocess.run(
                    command, cwd=ROOT, env=env, capture_output=True, check=False
                )
                if run.returncode:
                    raise RuntimeError("Temporary AI browser database setup failed")
            with serve(url, Path(scratch), fixture_ai=True) as base:
                subprocess.run(
                    ["node", "backend/browser-ai.cjs"],
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "UP_DEMO_URL": base,
                        "UP_UI_EVIDENCE": str(args.output.resolve()),
                    },
                    check=True,
                    timeout=150,
                )
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


if __name__ == "__main__":
    main()
