"""Small rotations built from the seeded exercise and CoFID catalogs."""

from sqlalchemy import select

from .common import Problem
from .models import Exercise

STUDY_SHIFTS = {
    "ca 1": ("07:00", "09:50"),
    "ca 2": ("10:00", "12:30"),
    "ca 3": ("13:20", "16:10"),
    "ca 4": ("16:20", "19:00"),
}

WORKOUTS = (
    (
        "Ngực, vai và tay sau",
        (
            "Dumbbell_Bench_Press",
            "Dumbbell_Shoulder_Press",
            "Side_Lateral_Raise",
            "Triceps_Pushdown",
        ),
    ),
    (
        "Chân và thân giữa",
        ("Leg_Press", "Lying_Leg_Curls", "Standing_Calf_Raises", "Crunches"),
    ),
    (
        "Lưng và tay trước",
        ("Wide-Grip_Lat_Pulldown", "Seated_Cable_Rows", "Face_Pull", "Hammer_Curls"),
    ),
)


def default_workout(db, index):
    title, keys = WORKOUTS[index % len(WORKOUTS)]
    ids = dict(
        db.execute(
            select(Exercise.source_id, Exercise.id).where(Exercise.source_id.in_(keys))
        ).all()
    )
    if len(ids) != len(keys):
        raise Problem(422, "Thiếu bài tập trong thư viện. Hãy chọn buổi tập đã lưu.")
    return title, [{"exerciseId": ids[key], "sets": 3, "reps": 10} for key in keys]


BREAKFASTS = (
    ("Cháo yến mạch và chuối", (("11-789", 2), ("14-318", 1))),
    ("Sữa chua, táo và hạnh nhân", (("12-379", 2), ("14-319", 1), ("14-896", 0.2))),
    ("Khoai lang và sữa ít béo", (("13-646", 2), ("12-313", 2))),
)
MAIN_MEALS = (
    ("Cơm gà và bông cải", (("18-323", 1.5), ("11-862", 2), ("13-503", 1))),
    (
        "Cơm gạo lứt, đậu phụ và cà chua",
        (("11-869", 2), ("13-570", 1.5), ("13-519", 1)),
    ),
    ("Cá hồi, khoai tây và dưa chuột", (("16-420", 1), ("13-495", 2), ("13-523", 1))),
    ("Cơm thịt thăn và bông cải", (("11-862", 2), ("18-531", 1.5), ("13-503", 1))),
)


def default_meals(day):
    yield "breakfast", 7, *BREAKFASTS[day % len(BREAKFASTS)]
    yield "lunch", 12, *MAIN_MEALS[day % len(MAIN_MEALS)]
    yield "dinner", 20, *MAIN_MEALS[(day + 2) % len(MAIN_MEALS)]
