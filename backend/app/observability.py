"""Request telemetry with a fixed allowlist; never serialize request/user data."""

import json
import logging
import sys
from datetime import UTC, datetime


class RequestJsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "event": "request.completed",
                **getattr(record, "up_request", {}),
            },
            separators=(",", ":"),
        )


def configure_request_logging():
    for name in ("up.requests", "up.ai"):
        logger = logging.getLogger(name)
        if not any(getattr(h, "up_request_handler", False) for h in logger.handlers):
            handler = logging.StreamHandler(sys.stdout)
            handler.up_request_handler = True
            handler.setFormatter(RequestJsonFormatter())
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    # Uvicorn's default access log includes raw query strings. The structured
    # application logger is the sole access log in the supported entrypoint.
    logging.getLogger("uvicorn.access").disabled = True


def ai_completion(model, usage, provider="chatgpt"):
    metadata = {"event": "ai.response.completed", "provider": provider, "model": model}
    for field in ("input_tokens", "output_tokens"):
        value = usage.get(field)
        metadata[field] = value if type(value) is int and value >= 0 else None
    logging.getLogger("up.ai").info(
        "AI response completed", extra={"up_request": metadata}
    )


def ai_failure(provider, model, stage, status):
    logging.getLogger("up.ai").info(
        "AI attempt failed",
        extra={
            "up_request": {
                "event": "ai.attempt.failed",
                "provider": provider,
                "model": model,
                "stage": stage,
                "status": status,
            }
        },
    )


def response_headers(response, path, request_id):
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    if path.startswith("/api/v1/"):
        # CDN compression can weaken ETag "1" to W/"1", breaking If-Match writes.
        response.headers["Cache-Control"] = "private, no-store, no-transform"
    return response


def request_log(method, route, status, duration_ms, request_id):
    metadata = {
        "method": method,
        "route": route,
        "status": status,
        "durationMs": round(duration_ms, 2),
        "requestId": request_id,
    }
    logging.getLogger("up.requests").info(
        "%s %s %s %.1fms %s",
        method,
        route,
        status,
        duration_ms,
        request_id,
        extra={"up_request": metadata},
    )


def request_route(request, limited=False):
    route = request.scope.get("route")
    if route is None:
        return request.url.path if limited else "unmatched"
    path = route.path
    # FastAPI's included-router route object can retain its unprefixed path.
    if request.url.path.startswith("/api/v1/") and not path.startswith("/api/v1/"):
        path = "/api/v1" + path
    return path
