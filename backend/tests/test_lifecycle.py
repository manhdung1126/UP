from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace

import pytest
from app.compatibility import event_v1_to_v2, event_v2_to_v1
from demo import local


def test_event_version_adapter_keeps_v1_consumer_and_rolls_back_without_db_change(
    client, auth
):
    original = {
        "title": "Compatibility event",
        "startAt": "2026-12-07T02:00:00Z",
        "endAt": "2026-12-07T03:00:00Z",
    }
    response = client.post("/api/v1/events", headers=auth, json=original)
    assert response.status_code == 201
    v1 = response.json()
    before = deepcopy(v1)
    v2 = event_v1_to_v2(v1)
    assert v2["timeRange"] == {"startAt": v1["startAt"], "endAt": v1["endAt"]}
    assert "startAt" not in v2 and v1 == before
    assert event_v2_to_v1(v2) == v1
    # A hypothetical v2 consumer can schedule through the adapter into the real v1 API.
    v2_request = {
        "title": "From v2 adapter",
        "timeRange": {
            "startAt": "2026-12-08T02:00:00Z",
            "endAt": "2026-12-08T03:00:00Z",
        },
    }
    adapted = client.post(
        "/api/v1/events", headers=auth, json=event_v2_to_v1(v2_request)
    )
    assert adapted.status_code == 201
    assert event_v1_to_v2(adapted.json())["timeRange"] == v2_request["timeRange"]
    # Rollback: switch off the boundary adapter; existing v1 data/consumer is unchanged.
    read = client.get(response.headers["location"], headers=auth)
    assert read.json() == v1 and read.headers["etag"] == response.headers["etag"]
    assert client.get("/api/v2/events", headers=auth).status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"startAt": "x", "timeRange": {}},
        {"timeRange": {"startAt": "x"}},
        {"timeRange": {"startAt": "x", "endAt": "y", "zone": "z"}},
    ],
)
def test_version_adapter_rejects_ambiguous_fields(payload):
    with pytest.raises(ValueError):
        event_v2_to_v1(payload)


@pytest.mark.parametrize("scenario", ["owned", "unrelated", "stuck"])
def test_local_start_replaces_only_an_owned_api(tmp_path, monkeypatch, scenario):
    pid_file = tmp_path / "api.pid"
    pid_file.write_text("123")
    actions = []

    def process_info(args, **kwargs):
        if args[0] == "ps":
            command = f"Python -m uvicorn app.asgi:app --host 127.0.0.1 --port {local.API_PORT}"
            return SimpleNamespace(stdout=command if not stopped() else "")
        assert args[0] == "/usr/sbin/lsof"
        cwd = tmp_path / "other" if scenario == "unrelated" else tmp_path
        return SimpleNamespace(stdout=f"n{cwd}\n")

    def stopped():
        return scenario == "owned" and "stop" in actions

    def signal_process(pid, sig):
        assert (pid, sig) == (123, local.signal.SIGTERM)
        actions.append("stop")

    def spawn(*args, **kwargs):
        actions.append("launch")
        return SimpleNamespace(pid=456)

    def run(args, **kwargs):
        actions.append(args[2])

    def execute(statement, parameters):
        assert statement == "SELECT 1 FROM pg_database WHERE datname=%s"
        assert parameters == ("up_recovered_20261214",)
        return SimpleNamespace(fetchone=lambda: (1,))

    database = SimpleNamespace(execute=execute)
    monkeypatch.setattr(local, "ROOT", tmp_path)
    monkeypatch.setattr(local, "STATE", tmp_path)
    monkeypatch.setattr(local, "PID", pid_file)
    monkeypatch.setattr(local, "bootstrap", lambda: None)
    monkeypatch.setattr(local, "database_name", lambda: "up_recovered_20261214")
    monkeypatch.setattr(local, "pg_running", lambda: True)
    monkeypatch.setattr(local, "connect", lambda db: nullcontext(database))
    monkeypatch.setattr(local, "environment", dict)
    monkeypatch.setattr(local, "run", run)
    monkeypatch.setattr(local, "occupied", lambda port: not stopped())
    monkeypatch.setattr(local, "ready", lambda: True)
    monkeypatch.setattr(local, "os", SimpleNamespace(kill=signal_process, environ={}))
    monkeypatch.setattr(local, "time", SimpleNamespace(sleep=lambda delay: None))
    monkeypatch.setattr(
        local,
        "subprocess",
        SimpleNamespace(
            run=process_info, Popen=spawn, DEVNULL=local.subprocess.DEVNULL
        ),
    )

    if scenario == "owned":
        local.start()
        assert actions == ["stop", "alembic", "app.seed", "launch"]
        assert pid_file.read_text() == "456"
    else:
        with pytest.raises(
            RuntimeError, match="8000" if scenario == "unrelated" else "dừng"
        ):
            local.start()
        assert actions == ([] if scenario == "unrelated" else ["stop"])
        if scenario == "stuck":
            assert pid_file.read_text() == "123"


@pytest.mark.parametrize(
    "name", ["postgres", "up_bad-name", "up_x;DROP", "up_" + "x" * 64]
)
def test_recovery_database_selection_rejects_unsafe_or_unrelated_names(
    tmp_path, monkeypatch, name
):
    monkeypatch.setattr(local, "CONFIG", tmp_path / "missing.json")
    monkeypatch.setenv("UP_DEMO_DATABASE", name)
    with pytest.raises(ValueError, match=r"up_\*"):
        local.database_name()


def test_recovered_database_can_be_selected_persistently_without_overwriting_source(
    tmp_path, monkeypatch
):
    import json

    config = tmp_path / "config.json"
    config.write_text(json.dumps({"database": "up_recovered_20261214"}))
    monkeypatch.setattr(local, "CONFIG", config)
    monkeypatch.delenv("UP_DEMO_DATABASE", raising=False)
    assert local.database_name() == "up_recovered_20261214"
    monkeypatch.setenv("UP_DEMO_DATABASE", "up_week13_demo")
    assert local.database_name() == "up_week13_demo"
    assert json.loads(config.read_text())["database"] == "up_recovered_20261214"
