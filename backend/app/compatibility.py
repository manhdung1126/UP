"""Executable lifecycle scenario only; no /api/v2 endpoint is published.

The boundary adapter preserves a v1 Event consumer while a hypothetical v2
consumer uses a timeRange object. Storage and Core stay on the v1 fields.
"""

from copy import deepcopy


def event_v1_to_v2(event):
    result = deepcopy(event)
    result["timeRange"] = {
        "startAt": result.pop("startAt"),
        "endAt": result.pop("endAt"),
    }
    return result


def event_v2_to_v1(event):
    result = deepcopy(event)
    if "startAt" in result or "endAt" in result:
        raise ValueError("Use only timeRange in the v2 representation.")
    window = result.pop("timeRange")
    if set(window) != {"startAt", "endAt"}:
        raise ValueError("timeRange must contain exactly startAt and endAt.")
    result.update(window)
    return result
