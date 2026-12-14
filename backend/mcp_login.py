"""Create a short scoped MCP session; password is prompted, never a CLI argument."""

import getpass
import json
import os
from pathlib import Path

import httpx
from mcp_server import connection


def main():
    path = Path(
        os.environ.get(
            "UP_MCP_TOKEN_FILE",
            Path(__file__).resolve().parents[1] / ".local-demo/mcp-session.json",
        )
    )
    if path.exists():
        raise SystemExit(
            "Session file exists. Remove the expired private file explicitly before renewing."
        )
    email = input("UP email: ").strip()
    password = getpass.getpass("UP password (not saved): ")
    base = "http://127.0.0.1:8000"
    with httpx.Client(
        base_url=base, timeout=10, follow_redirects=False, trust_env=False
    ) as client:
        login = client.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
        if login.status_code != 200:
            raise SystemExit("UP login failed. No credentials saved.")
        pair = login.json()
        headers = {"Authorization": "Bearer " + pair["accessToken"]}
        response = client.post(
            "/api/v1/auth/tool-token",
            headers=headers,
            json={"scopes": ["context:read", "proposal:create"]},
        )
        # Discard the full token pair; only the short scoped token is retained.
        if response.status_code != 200:
            raise SystemExit("Could not create scoped MCP session.")
        document = response.json()
    document["baseUrl"] = base
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(document, output)
    connection()  # Check the same constraints the MCP process uses.
    print("Private MCP session saved for 15 minutes. It cannot apply changes.")


if __name__ == "__main__":
    main()
