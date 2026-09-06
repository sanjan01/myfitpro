from workout_db import add_workout, get_workouts

add_workout(
    1,
    "2026-06-29",
    "Bench Press",
    45,
    320
)

print(get_workouts(1))