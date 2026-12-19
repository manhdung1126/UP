"""Locust load-test scenario for staging/VPS capacity evaluation (p50/p95/p99).

Run against an isolated test deployment, never against personal/production data:
    locust -f backend/locustfile.py --headless --host http://127.0.0.1:8000 -u 20 -r 5 -t 30s
"""

from uuid import uuid4

from locust import HttpUser, between, task


class UPUser(HttpUser):
    wait_time = between(0.5, 1.5)

    def on_start(self):
        self.headers = {}
        self.ready = False
        email = f"locust-{uuid4()}@example.test"
        password = "Locust-load-password-2026"

        reg = self.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "displayName": "Load User"},
            name="POST /api/v1/auth/register",
        )
        if reg.status_code != 201:
            return

        login = self.client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
            name="POST /api/v1/auth/login",
        )
        if login.status_code != 200:
            return

        token = login.json()["accessToken"]
        self.headers = {"Authorization": f"Bearer {token}"}

        draft = self.client.post(
            "/api/v1/week-plans",
            headers=self.headers,
            json={
                "weekStart": "2026-12-14",
                "mode": "mock",
                "goals": {"focus": "Locust load check", "workoutDaysPerWeek": 3},
            },
            name="POST /api/v1/week-plans",
        )
        if draft.status_code == 201:
            location = draft.headers.get("location")
            etag = draft.headers.get("etag")
            if location and etag:
                self.client.post(
                    f"{location}:accept",
                    headers={
                        **self.headers,
                        "If-Match": etag,
                        "Idempotency-Key": str(uuid4()),
                    },
                    json={"acceptAll": True},
                    name="POST /api/v1/week-plans/{id}:accept",
                )
        self.ready = True

    @task(4)
    def read_timeline(self):
        if not self.ready:
            return
        self.client.get(
            "/api/v1/timeline",
            headers=self.headers,
            params={
                "fromDate": "2026-12-14",
                "toDate": "2026-12-15",
                "timezone": "Asia/Ho_Chi_Minh",
            },
            name="GET /api/v1/timeline",
        )

    @task(3)
    def list_tasks(self):
        if not self.ready:
            return
        self.client.get(
            "/api/v1/tasks",
            headers=self.headers,
            params={"page": 1, "size": 20},
            name="GET /api/v1/tasks",
        )

    @task(2)
    def read_nutrition_summary(self):
        if not self.ready:
            return
        self.client.get(
            "/api/v1/nutrition-summary",
            headers=self.headers,
            params={"date": "2026-12-14"},
            name="GET /api/v1/nutrition-summary",
        )

    @task(1)
    def create_and_delete_task(self):
        if not self.ready:
            return
        created = self.client.post(
            "/api/v1/tasks",
            headers=self.headers,
            json={"title": f"Load task {uuid4().hex[:8]}", "priority": "medium"},
            name="POST /api/v1/tasks",
        )
        if created.status_code == 201:
            location = created.headers.get("location")
            etag = created.headers.get("etag")
            if location and etag:
                self.client.delete(
                    location,
                    headers={**self.headers, "If-Match": etag},
                    name="DELETE /api/v1/tasks/{id}",
                )
