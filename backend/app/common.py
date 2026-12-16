from datetime import UTC, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import PlanningContext, now


class APIModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
        extra="forbid",
        allow_inf_nan=False,
    )


class Problem(Exception):
    def __init__(self, status, detail, errors=None):
        self.status = status
        self.detail = detail
        self.errors = errors


def problem_response(status, detail, instance="", errors=None):
    titles = {
        400: "Yêu cầu không hợp lệ",
        401: "Chưa xác thực",
        403: "Thiếu quyền",
        404: "Không tìm thấy",
        409: "Xung đột",
        412: "Phiên bản đã cũ",
        413: "Nội dung quá lớn",
        422: "Dữ liệu không hợp lệ",
        428: "Thiếu If-Match",
        429: "Quá nhiều yêu cầu",
        503: "Dịch vụ chưa sẵn sàng",
    }
    body = {
        "type": f"https://up.example/problems/{status}",
        "title": titles.get(status, "Lỗi máy chủ"),
        "status": status,
        "detail": detail,
        "instance": instance,
    }
    if errors:
        body["errors"] = errors
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
    return JSONResponse(
        body, status_code=status, media_type="application/problem+json", headers=headers
    )


def get_db(request: Request):
    with request.app.state.sessions.begin() as db:
        yield db


DB = Annotated[Session, Depends(get_db, scope="function")]


def lock_context(db, user_id):
    context = db.scalar(
        select(PlanningContext)
        .where(PlanningContext.user_id == user_id)
        .with_for_update()
    )
    if context is None:
        raise Problem(409, "Planning context chưa được khởi tạo.")
    return context


def bump_context(context):
    context.revision += 1


def owned(db, model, resource_id, user_id, lock=False):
    query = select(model).where(model.id == resource_id, model.user_id == user_id)
    if lock:
        query = query.with_for_update()
    resource = db.scalar(query)
    if resource is None:
        raise Problem(404, "Không có tài nguyên với id này.")
    return resource


def check_version(resource, header):
    if header is None:
        raise Problem(428, "Cần gửi header If-Match.")
    if header != f'"{resource.version}"':
        raise Problem(412, "Tài nguyên đã thay đổi. Hãy tải lại dữ liệu.")


def etag(response: Response, resource):
    response.headers["ETag"] = f'"{resource.version}"'


def touch(resource):
    resource.version += 1
    resource.updated_at = now()


def aware(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Thời điểm phải có múi giờ.")
    return value.astimezone(UTC)


def local_day_bounds(timezone_name, local_date, days=1):
    zone = ZoneInfo(timezone_name)
    start = aware(datetime.combine(local_date, time.min, zone))
    end = aware(datetime.combine(local_date + timedelta(days=days), time.min, zone))
    return start, end


class RequestBodyLimit:
    """Bound body bytes before JSON parsing, including streamed requests."""

    def __init__(self, app, maximum=256 * 1024):
        self.app = app
        self.maximum = maximum

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        body = bytearray()
        maximum = (
            1024 * 1024
            if scope["path"] == "/api/v1/ai/schedule-image"
            else self.maximum
        )
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > maximum:
                response = problem_response(
                    413,
                    f"Nội dung yêu cầu tối đa {maximum // 1024} KiB.",
                    scope["path"],
                )
                return await response(scope, receive, send)
            if not message.get("more_body", False):
                break
        delivered = False

        async def buffered_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        return await self.app(scope, buffered_receive, send)


def page_query(page: int = 1, size: int = 20):
    if page < 1 or size < 1 or size > 100:
        raise Problem(422, "page >= 1 và size từ 1 đến 100.")
    return page, size


def page_slice(db, query, page, size, order_by):
    page, size = page_query(page, size)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = order_by if isinstance(order_by, (tuple, list)) else (order_by,)
    sliced = query.order_by(*order).offset((page - 1) * size).limit(size)
    return sliced, page, size, total


def paginate(db, query, page, size, order_by, transform=None):
    sliced, page, size, total = page_slice(db, query, page, size, order_by)
    rows = db.scalars(sliced).all()
    items = [transform(r) for r in rows] if transform else rows
    return {"items": items, "page": page, "size": size, "total": total}
