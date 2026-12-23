"""Local PostgreSQL + one API worker for the Intel Mac demo. No Docker required."""

import argparse
import base64
import hashlib
import json
import os
import platform
import re
import secrets
import signal
import socket
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".local-demo"
PYTHON = ROOT / ".venv-up/bin/python"
PG = STATE / "postgres-package/package/native/bin"
DATA = STATE / "pgdata"
CONFIG = STATE / "config.json"
PID = STATE / "api.pid"
PGWEB = STATE / "pgweb/pgweb"
PGWEB_PID = STATE / "pgweb.pid"
DB_PORT = 55432
API_PORT = 8000
DATABASE = "up_week13_demo"
ARCHIVE_URL = "https://registry.npmjs.org/@embedded-postgres/darwin-x64/-/darwin-x64-17.7.0-beta.15.tgz"
ARCHIVE_SHA512 = "KXXBbiyJ8fNYNQt9ondhVUayQ0+qCi6Uoma23Oa40xoyzXY6kRNjXwlGB7Bvf9ZV8PsiBdlnEv/fSpYeRcDjSA=="
PGWEB_URL = (
    "https://github.com/sosedoff/pgweb/releases/download/v0.16.2/pgweb_darwin_amd64.zip"
)
PGWEB_SHA256 = "7da8a38bdfd9ea233364c8ffb3cf7f4c7af8a459300b79668170e1df8300d9ab"


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], cwd=ROOT, check=True, **kwargs)


def config():
    STATE.mkdir(mode=0o700, exist_ok=True)
    if not CONFIG.exists():
        fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(
                {
                    "db_password": secrets.token_hex(24),
                    "jwt_secret": secrets.token_hex(32),
                },
                stream,
            )
    return json.loads(CONFIG.read_text())


def database_name():
    stored = json.loads(CONFIG.read_text()).get("database") if CONFIG.exists() else None
    name = os.environ.get("UP_DEMO_DATABASE") or stored or DATABASE
    if not isinstance(name, str) or not re.fullmatch(r"up_[a-z0-9_]{1,59}", name):
        raise ValueError(
            "Demo database must be an up_* name with lowercase letters, digits and underscores."
        )
    return name


def environment():
    cfg = config()
    return {
        **os.environ,
        "PYTHONPATH": str(ROOT / "backend"),
        "UP_DATABASE_URL": f"postgresql+psycopg://up:{cfg['db_password']}@127.0.0.1:{DB_PORT}/{database_name()}",
        "UP_JWT_SECRET": cfg["jwt_secret"],
        "UP_AI_LOCAL": "1",
        "UP_AI_DIRECTORY": str(STATE / "chatgpt"),
        "UP_AI_ORIGIN": f"http://127.0.0.1:{API_PORT}",
    }


def occupied(port):
    with socket.socket() as client:
        client.settimeout(1)
        return client.connect_ex(("127.0.0.1", port)) == 0


def managed_api():
    if not PID.exists():
        return None
    pid = int(PID.read_text())
    check = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="],
        check=False,
        capture_output=True,
        text=True,
    )
    expected = f" -m uvicorn app.asgi:app --host 127.0.0.1 --port {API_PORT}"
    if expected not in check.stdout:
        return None
    # Framework Python on macOS rewrites argv[0] to Python.app, even inside a venv.
    # Match the owned PID, Uvicorn arguments AND working directory before stopping it.
    cwd = subprocess.run(
        ["/usr/sbin/lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
        check=False,
        capture_output=True,
        text=True,
    )
    return pid if "n" + str(ROOT) in cwd.stdout.splitlines() else None


def stop_api():
    pid = managed_api()
    if pid is not None:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        for _ in range(30):
            if managed_api() != pid:
                break
            time.sleep(0.2)
        else:
            raise RuntimeError(f"Chưa dừng được API demo (PID {pid}).")
    PID.unlink(missing_ok=True)


def pg_running():
    if not (DATA / "PG_VERSION").exists():
        return False
    return (
        subprocess.run(
            [str(PG / "pg_ctl"), "-D", str(DATA), "status"],
            check=False,
            capture_output=True,
        ).returncode
        == 0
    )


def ready():
    try:
        with urlopen(f"http://127.0.0.1:{API_PORT}/ready", timeout=2) as response:
            return json.load(response) == {"status": "ready"}
    except (OSError, ValueError):
        return False


def bootstrap():
    if platform.system() != "Darwin" or platform.machine() != "x86_64":
        raise RuntimeError(
            "Bộ khởi động này dành cho macOS Intel. Máy khác dùng Compose theo README."
        )
    config()
    if not (PG / "postgres").exists():
        print("Tải PostgreSQL 17.7 cho Mac Intel (khoảng 51 MB)…", flush=True)
        archive = STATE / "postgres-17.7.tgz"
        with urlopen(ARCHIVE_URL, timeout=45) as source, archive.open("wb") as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)
        digest = base64.b64encode(
            hashlib.sha512(archive.read_bytes()).digest()
        ).decode()
        if digest != ARCHIVE_SHA512:
            raise RuntimeError("Checksum PostgreSQL không đúng; dừng cài đặt.")
        with tarfile.open(archive) as package:
            package.extractall(STATE / "postgres-package", filter="data")
    package = PG.parent.parent
    for link in json.loads((package / "native/pg-symlinks.json").read_text()):
        source, target = package / link["source"], package / link["target"]
        if not target.exists() and not target.is_symlink():
            target.symlink_to(source.name)
    if not PYTHON.exists():
        run([sys.executable, "-m", "venv", ROOT / ".venv-up"])
    check = subprocess.run(
        [
            str(PYTHON),
            "-c",
            (
                "import importlib.metadata as m; from pathlib import Path; "
                "pins=Path('backend/requirements.lock').read_text().splitlines(); "
                "raise SystemExit(any(m.version(line.split('==')[0]) != line.split('==')[1] for line in pins if '==' in line))"
            ),
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    if check.returncode:
        run(
            [
                PYTHON,
                "-m",
                "pip",
                "install",
                "--only-binary=:all:",
                "-r",
                ROOT / "backend/requirements.lock",
            ]
        )
    if Path(sys.prefix).resolve() != (ROOT / ".venv-up").resolve():
        os.execv(
            str(PYTHON), [str(PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]]
        )


def connect(database=None):
    database = database or database_name()
    import psycopg

    return psycopg.connect(
        host="127.0.0.1",
        port=DB_PORT,
        user="up",
        password=config()["db_password"],
        dbname=database,
        autocommit=True,
        connect_timeout=3,
    )


def ensure_postgres():
    """Return True only if this call started the local cluster."""
    if not pg_running():
        if occupied(DB_PORT):
            raise RuntimeError("Cổng 55432 đang được dùng bởi database khác.")
        if not (DATA / "PG_VERSION").exists():
            password_file = STATE / "initdb-password"
            fd = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as stream:
                stream.write(config()["db_password"])
            try:
                run(
                    [
                        PG / "initdb",
                        "-D",
                        DATA,
                        "-U",
                        "up",
                        "--pwfile",
                        password_file,
                        "--auth-host=scram-sha-256",
                        "--auth-local=trust",
                        "--locale=C",
                        "--encoding=UTF8",
                    ],
                    stdout=subprocess.DEVNULL,
                )
            finally:
                password_file.unlink(missing_ok=True)
        settings = f"-h 127.0.0.1 -p {DB_PORT} -c unix_socket_directories='' -c shared_buffers=32MB -c max_connections=20 -c max_parallel_workers=0 -c max_parallel_workers_per_gather=0 -c autovacuum_max_workers=1"
        run(
            [
                PG / "pg_ctl",
                "-D",
                DATA,
                "-l",
                STATE / "postgres.log",
                "-o",
                settings,
                "-w",
                "start",
            ]
        )
        return True
    return False


def start():
    bootstrap()
    selected_database = database_name()
    # Start from the current code and migrate before serving any request.
    stop_api()
    if occupied(API_PORT):
        raise RuntimeError(
            "Cổng 8000 đang do tiến trình khác dùng. Không tự dừng tiến trình đó."
        )
    ensure_postgres()
    with connect("postgres") as connection:
        if not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (selected_database,)
        ).fetchone():
            connection.execute(f"CREATE DATABASE {selected_database}")
    env = environment()
    run(
        [PYTHON, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        env=env,
    )
    run([PYTHON, "-m", "app.seed"], env=env)
    with (STATE / "api.log").open("a") as log:
        process = subprocess.Popen(
            [
                str(PYTHON),
                "-m",
                "uvicorn",
                "app.asgi:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(API_PORT),
                "--workers",
                "1",
                "--no-access-log",
            ],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    PID.write_text(str(process.pid))
    for _ in range(30):
        if ready():
            print("\nSẴN SÀNG — PostgreSQL thật + FastAPI, 1 worker")
            print("Giao diện: http://127.0.0.1:8000/")
            print("Swagger:   http://127.0.0.1:8000/docs")
            print("Demo:      mở backend/demo/02-demo.command")
            return
        time.sleep(0.5)
    raise RuntimeError(f"API chưa sẵn sàng. Xem {STATE / 'api.log'}")


def stop():
    if PGWEB_PID.exists():
        pid = int(PGWEB_PID.read_text())
        check = subprocess.run(
            ["ps", "-p", str(pid), "-o", "command="],
            check=False,
            capture_output=True,
            text=True,
        )
        if str(PGWEB) + " --bind 127.0.0.1 --listen 8081" in check.stdout:
            os.kill(pid, signal.SIGTERM)
        PGWEB_PID.unlink(missing_ok=True)
    stop_api()
    if pg_running():
        run([PG / "pg_ctl", "-D", DATA, "-m", "fast", "-w", "stop"])
    print("Đã dừng dịch vụ demo. Database và cấu hình vẫn được giữ.")


def database_browser():
    if not ready():
        start()
    if not PGWEB.exists():
        PGWEB.parent.mkdir(parents=True, exist_ok=True)
        archive = PGWEB.parent / "download.zip"
        with urlopen(PGWEB_URL, timeout=45) as response:
            raw = response.read()
        if hashlib.sha256(raw).hexdigest() != PGWEB_SHA256:
            raise RuntimeError("Checksum Pgweb không đúng; dừng cài đặt.")
        archive.write_bytes(raw)
        with zipfile.ZipFile(archive) as package:
            PGWEB.write_bytes(package.read("pgweb_darwin_amd64"))
        PGWEB.chmod(0o755)
    if occupied(8081):
        owned = False
        if PGWEB_PID.exists():
            pid = int(PGWEB_PID.read_text())
            command = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                check=False,
                capture_output=True,
                text=True,
            )
            owned = str(PGWEB) + " --bind 127.0.0.1 --listen 8081" in command.stdout
        if not owned:
            raise RuntimeError("Cổng 8081 đang do tiến trình khác dùng.")
    else:
        env = {
            **os.environ,
            "PGWEB_DATABASE_URL": f"postgres://up:{config()['db_password']}@127.0.0.1:{DB_PORT}/{database_name()}?sslmode=disable",
        }
        with (STATE / "pgweb.log").open("a") as log:
            process = subprocess.Popen(
                [
                    str(PGWEB),
                    "--bind",
                    "127.0.0.1",
                    "--listen",
                    "8081",
                    "--readonly",
                    "--lock-session",
                    "--skip-open",
                    "--no-ssh",
                ],
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
        PGWEB_PID.write_text(str(process.pid))
    for _ in range(30):
        if occupied(8081):
            print("Xem PostgreSQL bằng bảng trên trình duyệt: http://127.0.0.1:8081/")
            print("Bấm workout_sessions / workout_sets / users ở danh sách Tables.")
            print("Giao diện dùng kết nối chỉ đọc; ứng dụng vẫn ghi dữ liệu qua API.")
            subprocess.run(
                ["open", "-a", "Google Chrome", "http://127.0.0.1:8081/"], check=True
            )
            return
        time.sleep(0.2)
    raise RuntimeError("Pgweb chưa khởi động. Xem .local-demo/pgweb.log")


def database_check():
    with connect() as connection:
        print("PostgreSQL:", connection.execute("SHOW server_version").fetchone()[0])
        print(
            "Migration:",
            connection.execute("SELECT version_num FROM alembic_version").fetchone()[0],
        )
        for name in ["users", "exercises", "foods", "workout_sessions", "workout_sets"]:
            print(
                name, connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            )
        latest = STATE / "last-demo.json"
        if latest.exists():
            demo = json.loads(latest.read_text())
            row = connection.execute(
                "SELECT s.id, s.title, s.status, s.version, count(t.id), coalesce(sum(t.reps*t.weight_kg),0) FROM workout_sessions s LEFT JOIN workout_sets t ON t.session_id=s.id WHERE s.id=%s GROUP BY s.id",
                (demo["sessionId"],),
            ).fetchone()
            if not row:
                raise RuntimeError(
                    "Không thấy session của lần demo gần nhất trong database."
                )
            print("\nĐỌC TRỰC TIẾP DATABASE (cùng sessionId):")
            print("id / title / status / version / số set / volume kg")
            print(" / ".join(str(value) for value in row))
            if row[2] != "completed" or row[4] != 1 or row[5] != 500:
                raise RuntimeError("Dữ liệu cuối không đúng kịch bản demo.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["start", "stop", "status", "db", "restart", "browse"]
    )
    args = parser.parse_args()
    if args.action == "start":
        start()
    elif args.action == "stop":
        stop()
    elif args.action == "restart":
        stop()
        start()
    elif args.action == "db":
        database_check()
    elif args.action == "browse":
        database_browser()
    else:
        print("API ready:", ready(), "| PostgreSQL đang chạy:", pg_running())


if __name__ == "__main__":
    try:
        os.nice(10)
        main()
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 - interactive launcher reports failures without killing unrelated services
        print(f"\nDỪNG: {error}", file=sys.stderr)
        sys.exit(1)
