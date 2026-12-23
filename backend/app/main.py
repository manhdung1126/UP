import json
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException

from . import (
    ai,
    ai_queue,
    demo_membership,
    fitness,
    identity,
    nutrition,
    planner,
    plans,
    rescue,
    reusable,
    timeline,
    week_schedule,
)
from .chatgpt import ChatGPT
from .common import Problem, RequestBodyLimit, problem_response
from .gemini_models import DEFAULT_GEMINI_MODELS
from .llm_provider import APIKeyProvider
from .observability import request_log, request_route, response_headers

ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def lifespan(app):
    worker = ai_queue.start_worker(app) if app.state.ai_queue_enabled else None
    try:
        yield
    finally:
        if worker:
            stop, thread = worker
            stop.set()
            thread.join(timeout=1)


def create_app(database_url=None, jwt_secret=None):
    database_url = database_url or os.environ.get("UP_DATABASE_URL")
    jwt_secret = jwt_secret or os.environ.get("UP_JWT_SECRET", "")
    if not database_url or not database_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("Set UP_DATABASE_URL to a PostgreSQL psycopg URL.")
    if len(jwt_secret) < 32:
        raise RuntimeError("UP_JWT_SECRET must contain at least 32 characters.")
    app = FastAPI(
        title="UP API",
        version="1.8.0-final",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.ai_queue_enabled = True
    app.state.engine = create_engine(
        database_url, pool_pre_ping=True, connect_args={"options": "-c timezone=UTC"}
    )
    app.state.sessions = sessionmaker(app.state.engine, expire_on_commit=False)
    app.state.jwt_secret = jwt_secret
    app.state.dummy_password = identity.password_hash("invalid-password-placeholder")
    app.state.ai_origin = os.environ.get("UP_AI_ORIGIN", "http://127.0.0.1:8000")
    app.state.demo_admin_emails = {
        email.strip().lower()
        for email in os.environ.get("UP_DEMO_ADMIN_EMAILS", "").split(",")
        if email.strip()
    }
    app.state.chatgpt = ChatGPT(
        os.environ.get("UP_AI_DIRECTORY", str(ROOT / ".local-demo/chatgpt")),
        enabled=os.environ.get("UP_AI_LOCAL") == "1",
    )
    app.state.llm_provider = APIKeyProvider(
        api_key=os.environ.get("UP_LLM_API_KEY", ""),
        base_url=os.environ.get("UP_LLM_BASE_URL", ""),
        models=os.environ.get("UP_LLM_MODEL", "") or DEFAULT_GEMINI_MODELS,
        timeout_seconds=os.environ.get("UP_LLM_TIMEOUT_SECONDS", "15"),
    )
    app.state.groq_provider = APIKeyProvider(
        api_key=os.environ.get("UP_GROQ_API_KEY", ""),
        base_url="https://api.groq.com/openai/v1",
        models=os.environ.get("UP_GROQ_MODEL", "openai/gpt-oss-20b"),
        timeout_seconds=os.environ.get("UP_GROQ_TIMEOUT_SECONDS", "25"),
    )
    app.state.openrouter_provider = APIKeyProvider(
        api_key=os.environ.get("UP_OPENROUTER_API_KEY", ""),
        base_url="https://openrouter.ai/api/v1",
        models=os.environ.get("UP_OPENROUTER_MODEL", "openrouter/free"),
        timeout_seconds=os.environ.get("UP_OPENROUTER_TIMEOUT_SECONDS", "30"),
    )

    # Per-process limiter for the single-worker Compose demo.
    buckets = defaultdict(deque)
    bucket_lock = Lock()

    app.add_middleware(RequestBodyLimit)

    @app.middleware("http")
    async def request_metadata(request, call_next):
        start = time.monotonic()
        request_id = str(uuid4())
        request.state.up_request_id = request_id

        def complete(response):
            # Use route templates; unknown paths and query strings can contain secrets.
            label = request_route(request, limited)
            request_log(
                request.method,
                label,
                response.status_code,
                (time.monotonic() - start) * 1000,
                request_id,
            )
            return response_headers(response, request.url.path, request_id)

        limited = request.method == "POST" and request.url.path in {
            "/api/v1/ai/week-plan-requests",
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/week-plans",
            "/api/v1/rescue-proposals",
            "/api/v1/ai/chatgpt/connect",
            "/api/v1/ai/week-plans",
            "/api/v1/ai/schedule-image",
            "/api/v1/auth/tool-token",
        }
        if limited:
            key = (request.client.host, request.url.path)
            with bucket_lock:
                bucket = buckets[key]
                while bucket and bucket[0] < start - 60:
                    bucket.popleft()
                rejected = len(bucket) >= 30
                if not rejected:
                    bucket.append(start)
            if rejected:
                result = problem_response(
                    429, "Vui lòng thử lại sau một phút.", request.url.path
                )
                result.headers["Retry-After"] = "60"
                return complete(result)
        try:
            response = await call_next(request)
        except Exception:
            request_log(
                request.method,
                request_route(request),
                500,
                (time.monotonic() - start) * 1000,
                request_id,
            )
            raise
        return complete(response)

    @app.exception_handler(Problem)
    def problem(request: Request, error: Problem):
        return problem_response(
            error.status, error.detail, request.url.path, error.errors
        )

    @app.exception_handler(RequestValidationError)
    def validation(request: Request, error: RequestValidationError):
        errors = [
            {
                "field": ".".join(str(v) for v in item["loc"] if v != "body"),
                "message": item["msg"],
            }
            for item in error.errors()
        ]
        return problem_response(422, "Dữ liệu không hợp lệ.", request.url.path, errors)

    @app.exception_handler(IntegrityError)
    def integrity(request: Request, error: IntegrityError):
        return problem_response(
            409, "Dữ liệu bị trùng hoặc không còn hợp lệ.", request.url.path
        )

    @app.exception_handler(Exception)
    def internal_error(request: Request, error: Exception):
        response = problem_response(
            500, "Không thể hoàn tất yêu cầu.", request.url.path
        )
        return response_headers(
            response,
            request.url.path,
            getattr(request.state, "up_request_id", str(uuid4())),
        )

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException):
        return problem_response(error.status_code, str(error.detail), request.url.path)

    for module in (
        identity,
        demo_membership,
        planner,
        fitness,
        nutrition,
        plans,
        timeline,
        reusable,
        rescue,
        ai,
        ai_queue,
        week_schedule,
    ):
        app.include_router(module.router, prefix="/api/v1")

    @app.get("/healthz", include_in_schema=False)
    def health():
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    def ready():
        try:
            with app.state.engine.connect() as connection:
                connection.execute(text("SELECT 1 FROM users LIMIT 0"))
                # Probe both schema changes required from migration 0002.
                connection.execute(
                    text("SELECT created_resources FROM week_plan_items LIMIT 0")
                )
                connection.execute(text("SELECT id FROM idempotency_records LIMIT 0"))
                for table in ("events", "workout_sets", "meal_logs"):
                    connection.execute(text(f"SELECT deleted_at FROM {table} LIMIT 0"))
                connection.execute(text("SELECT id FROM resource_changes LIMIT 0"))
                connection.execute(text("SELECT id FROM rescue_proposals LIMIT 0"))
                connection.execute(text("SELECT user_id FROM foods LIMIT 0"))
                connection.execute(
                    text("SELECT routine_snapshot FROM workout_sessions LIMIT 0")
                )
                connection.execute(
                    text("SELECT template_snapshot FROM planned_meals LIMIT 0")
                )
                for table in ("workout_routines", "meal_templates"):
                    connection.execute(text(f"SELECT id FROM {table} LIMIT 0"))
                connection.execute(text("SELECT user_id FROM demo_memberships LIMIT 0"))
        except SQLAlchemyError:
            return problem_response(503, "Database chưa sẵn sàng.", "/ready")
        return {"status": "ready"}

    @app.get("/", include_in_schema=False)
    def frontend():
        return FileResponse(ROOT / "frontend/index.html")

    @app.get("/app.js", include_in_schema=False)
    def frontend_script():
        return FileResponse(ROOT / "frontend/app.js", media_type="text/javascript")

    @app.get("/experience.js", include_in_schema=False)
    def frontend_experience():
        return FileResponse(
            ROOT / "frontend/experience.js", media_type="text/javascript"
        )

    @app.get("/membership.js", include_in_schema=False)
    def frontend_membership():
        return FileResponse(ROOT / "frontend/membership.js", media_type="text/javascript")

    @app.get("/membership.css", include_in_schema=False)
    def frontend_membership_style():
        return FileResponse(ROOT / "frontend/membership.css", media_type="text/css")

    @app.get("/squat-video.js", include_in_schema=False)
    def frontend_squat_video():
        return FileResponse(
            ROOT / "frontend/squat-video.js", media_type="text/javascript"
        )

    @app.get("/exercise-media.js", include_in_schema=False)
    def frontend_exercise_media():
        return FileResponse(
            ROOT / "frontend/exercise-media.js", media_type="text/javascript"
        )

    @app.get("/schedule-import.js", include_in_schema=False)
    def frontend_schedule_import():
        return FileResponse(
            ROOT / "frontend/schedule-import.js", media_type="text/javascript"
        )

    @app.get("/schedule-template.csv", include_in_schema=False)
    def frontend_schedule_template():
        return FileResponse(
            ROOT / "frontend/schedule-template.csv",
            media_type="text/csv; charset=utf-8",
            filename="lich-ban.csv",
        )

    @app.get("/weekplan-timeline.js", include_in_schema=False)
    def frontend_weekplan_timeline():
        return FileResponse(
            ROOT / "frontend/weekplan-timeline.js", media_type="text/javascript"
        )

    @app.get("/styles.css", include_in_schema=False)
    def frontend_style():
        return FileResponse(ROOT / "frontend/styles.css", media_type="text/css")

    exercise_videos_dir = ROOT / "docs/assets/videos"
    if exercise_videos_dir.exists():
        app.mount(
            "/exercise-assets/videos",
            StaticFiles(directory=exercise_videos_dir),
            name="exercise-videos",
        )
    exercise_images_dir = ROOT / "docs/assets/exercises"
    if exercise_images_dir.exists():
        app.mount(
            "/exercise-assets/exercises",
            StaticFiles(directory=exercise_images_dir),
            name="exercise-images",
        )

    app.mount(
        "/api-assets",
        StaticFiles(directory=ROOT / "api/vendor/swagger-ui"),
        name="swagger-assets",
    )

    @app.get("/docs", include_in_schema=False)
    def swagger():
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="UP API",
            swagger_js_url="/api-assets/swagger-ui-bundle.js",
            swagger_css_url="/api-assets/swagger-ui.css",
            swagger_favicon_url="data:,",
            swagger_ui_parameters={"persistAuthorization": False, "validatorUrl": None},
        )

    def openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        contract = json.loads((ROOT / "api/openapi.bundle.json").read_text())
        schema.setdefault("components", {}).setdefault("securitySchemes", {})[
            "bearerAuth"
        ] = {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
        schema["components"]["schemas"]["Problem"] = {
            "type": "object",
            "required": ["type", "title", "status"],
            "properties": {
                "type": {"type": "string"},
                "title": {"type": "string"},
                "status": {"type": "integer"},
                "detail": {"type": "string"},
                "instance": {"type": "string"},
                "errors": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "field": {"type": "string"},
                            "message": {"type": "string"},
                        },
                        "required": ["field", "message"],
                    },
                },
            },
        }
        for route, operations in schema["paths"].items():
            relative = route.removeprefix("/api/v1")
            for method, operation in operations.items():
                source = contract["paths"].get(relative, {}).get(method, {})
                if source.get("operationId"):
                    operation["operationId"] = source["operationId"]
                if relative == "/ai/chatgpt/callback":
                    operation["security"] = []
                elif (
                    not relative.startswith("/auth/") or relative == "/auth/tool-token"
                ):
                    operation["security"] = [{"bearerAuth": []}]
                if relative != "/nutrition-profile":
                    # Missing conditional headers have custom 428/400 semantics;
                    # route defaults let those guards run instead of FastAPI's 422.
                    for parameter in operation.get("parameters", []):
                        if parameter["in"] == "header" and parameter["name"] in {
                            "If-Match",
                            "Idempotency-Key",
                        }:
                            parameter["required"] = True
                            parameter["schema"] = {"type": "string"}
                            if parameter["name"] == "Idempotency-Key":
                                parameter["schema"].update(minLength=1, maxLength=128)
                for status in [
                    "400",
                    "401",
                    "403",
                    "404",
                    "409",
                    "412",
                    "413",
                    "422",
                    "428",
                    "429",
                    "503",
                ]:
                    if status in source.get("responses", {}) or status == "422":
                        operation["responses"][status] = {
                            "description": "Problem Details",
                            "content": {
                                "application/problem+json": {
                                    "schema": {"$ref": "#/components/schemas/Problem"}
                                }
                            },
                        }
        app.openapi_schema = schema
        return schema

    app.openapi = openapi
    return app
