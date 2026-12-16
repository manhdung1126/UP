from datetime import UTC, date, datetime

from app.scheduling import calendar_gaps


def test_busy_evening_is_excluded_and_adjacent_windows_merge():
    days = calendar_gaps(
        [
            {"startAt": "2026-12-21T11:00:00Z", "endAt": "2026-12-21T12:00:00Z"},
            {"startAt": "2026-12-21T11:30:00Z", "endAt": "2026-12-21T12:30:00Z"},
            {"startAt": "2026-12-21T12:30:00Z", "endAt": "2026-12-21T13:00:00Z"},
        ],
        date(2026, 12, 21),
        "Asia/Ho_Chi_Minh",
    )
    assert days[0] == {
        "dayDate": "2026-12-21",
        "windows": [
            {
                "startAt": "2026-12-21T00:00:00+07:00",
                "endAt": "2026-12-21T18:00:00+07:00",
            },
            {
                "startAt": "2026-12-21T20:00:00+07:00",
                "endAt": "2026-12-22T00:00:00+07:00",
            },
        ],
    }
    assert len(days) == 7
    assert days[1]["windows"] == [
        {"startAt": "2026-12-22T00:00:00+07:00", "endAt": "2026-12-23T00:00:00+07:00"}
    ]


def test_overnight_and_fully_occupied_days_are_clipped():
    days = calendar_gaps(
        [
            {"startAt": "2026-12-20T12:00:00Z", "endAt": "2026-12-22T03:00:00Z"},
        ],
        date(2026, 12, 21),
        "Asia/Ho_Chi_Minh",
    )
    assert days[0]["windows"] == []
    assert days[1]["windows"][0]["startAt"] == "2026-12-22T10:00:00+07:00"


def test_dst_repeated_hour_preserves_actual_order_and_day_length():
    days = calendar_gaps(
        [
            {"startAt": "2026-11-01T05:30:00Z", "endAt": "2026-11-01T06:30:00Z"},
        ],
        date(2026, 10, 26),
        "America/New_York",
    )
    windows = days[6]["windows"]
    assert windows[0]["endAt"] == "2026-11-01T01:30:00-04:00"
    assert windows[1]["startAt"] == "2026-11-01T01:30:00-05:00"
    hours = sum(
        (
            datetime.fromisoformat(w["endAt"]).astimezone(UTC)
            - datetime.fromisoformat(w["startAt"]).astimezone(UTC)
        ).total_seconds()
        / 3600
        for w in windows
    )
    assert hours == 24  # 25-hour local day minus the occupied hour.
