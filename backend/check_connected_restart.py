"""Read-only persistence check using private state from browser-connected.cjs."""

import argparse
import json
import time
from pathlib import Path

import httpx
from check_deployment import checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--state", type=Path, default=Path(".local-demo/connected-ui-saved.json")
    )
    args = parser.parse_args()
    state = json.loads(args.state.read_text())
    with httpx.Client(base_url=args.base_url, timeout=15) as client:
        for _ in range(45):
            try:
                if client.get("/ready").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise AssertionError("Deployment did not become ready within 45 seconds")
        login = checked(
            client.post(
                "/api/v1/auth/login", json={k: state[k] for k in ["email", "password"]}
            )
        ).json()
        client.headers["Authorization"] = "Bearer " + login["accessToken"]
        for saved in state["snapshots"]:
            actual = checked(client.get(saved["uri"])).json()
            assert actual == saved["data"], "Persisted resource differs after restart"
    print(
        json.dumps(
            {
                "freshLogin": True,
                "unchangedResources": len(state["snapshots"]),
                "credentialsPublished": False,
            }
        )
    )


if __name__ == "__main__":
    main()
