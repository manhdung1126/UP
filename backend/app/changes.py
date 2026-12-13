"""Private correction history; never included in request logs or public catalogs."""

from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import inspect

from .models import ResourceChange


def snapshot(record):
    def encode(value):
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, (UUID, Decimal)):
            return str(value)
        return deepcopy(value)

    return {
        column.key: encode(getattr(record, column.key))
        for column in inspect(type(record)).columns
    }


def record_change(db, user_id, kind, record, before, after):
    db.add(
        ResourceChange(
            user_id=user_id,
            resource_type=kind,
            resource_id=record.id,
            operation="delete" if getattr(record, "deleted_at", None) else "update",
            before=before,
            after=after,
        )
    )
