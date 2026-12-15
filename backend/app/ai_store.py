"""Local-only credential vault. OAuth credentials never enter the app database."""

try:
    import fcntl
except ImportError:  # The optional Unix credential vault must not block API-key mode.
    fcntl = None
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from uuid import UUID, uuid4

from .common import Problem


class LocalVault:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.mutex = RLock()

    def prepare(self):
        if fcntl is None:
            raise Problem(503, "Kết nối ChatGPT local hiện cần macOS hoặc Linux.")
        if self.directory.is_symlink():
            raise RuntimeError("AI credential directory must not be a symlink.")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.directory.chmod(0o700)

    @contextmanager
    def locked(self):
        self.prepare()
        with self.mutex:
            fd = os.open(
                self.directory / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
            )
            with os.fdopen(fd, "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    def read(self, name, default):
        path = self.directory / name
        if path.is_symlink():
            raise RuntimeError("AI credential file must not be a symlink.")
        if not path.exists():
            return default
        if path.stat().st_mode & 0o077:
            raise RuntimeError("AI credential file must have owner-only permissions.")
        return json.loads(path.read_text())

    def write(self, name, value):
        fd, scratch = tempfile.mkstemp(prefix=".pending-", dir=self.directory)
        try:
            with os.fdopen(fd, "w") as output:
                json.dump(value, output, ensure_ascii=False)
                output.flush()
                os.fsync(output.fileno())
            os.replace(scratch, self.directory / name)
        finally:
            Path(scratch).unlink(missing_ok=True)

    def host_id(self):
        with self.locked():
            record = self.read("host.json", {})
            if not record:
                record = {"hostId": "urn:uuid:" + str(uuid4())}
                self.write("host.json", record)
            return record["hostId"]

    @staticmethod
    def filename(user_id):
        return str(UUID(str(user_id))) + ".json"

    def load(self, user_id):
        return self.read(self.filename(user_id), {"active": None, "profiles": []})

    def save(self, user_id, document):
        self.write(self.filename(user_id), document)

    @staticmethod
    def profile(document, profile_id=None):
        identifier = str(profile_id) if profile_id else document["active"]
        record = next((p for p in document["profiles"] if p["id"] == identifier), None)
        if record is None:
            raise Problem(
                404, "Không có kết nối ChatGPT này. Hãy kết nối tài khoản của bạn."
            )
        return record
