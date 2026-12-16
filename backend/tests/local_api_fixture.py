"""An owned, temporary single-worker API; never starts/stops the user's demo."""

import os
import secrets
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def serve(database_url, scratch, fixture_ai=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = {
        **os.environ,
        "UP_DATABASE_URL": database_url,
        "UP_JWT_SECRET": secrets.token_hex(32),
        "UP_AI_LOCAL": "0",
        "UP_AI_ORIGIN": base,
        "PYTHONPATH": str(ROOT / "backend") + os.pathsep + str(ROOT / "backend/tests"),
        "UP_AI_DIRECTORY": str(scratch / "ai-vault"),
    }
    target = "ai_browser_fixture:app" if fixture_ai else "app.asgi:app"
    with (scratch / "api.log").open("w") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                target,
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
                "--no-access-log",
            ],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            with httpx.Client(timeout=1, trust_env=False) as client:
                for _ in range(80):
                    try:
                        if client.get(base + "/ready").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    if process.poll() is not None:
                        raise RuntimeError("Owned test API stopped before readiness")
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Owned test API readiness timed out")
            yield base
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
