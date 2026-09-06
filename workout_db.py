from database import conn, cursor

def add_workout(user_id, date, exercise, duration, calories):
    cursor.execute(
        """
        INSERT INTO workouts
        (user_id, date, exercise, duration, calories)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, date, exercise, duration, calories)
    )
    conn.commit()


def get_workouts(user_id):
    cursor.execute(
        """
        SELECT date, exercise, duration, calories
        FROM workouts
        WHERE user_id = ?
        """,
        (user_id,)
    )
    return cursor.fetchall()