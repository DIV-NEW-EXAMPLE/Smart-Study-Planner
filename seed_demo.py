"""Seed a fresh demo database: demo account + realistic sample data.
Run: python seed_demo.py
Login after seeding -> demo@kcc.ac.in / demo123
"""
from datetime import date, timedelta
from werkzeug.security import generate_password_hash

from database import get_db_connection, init_db
from scheduler import generate_schedule


def seed():
    init_db()
    conn = get_db_connection()

    # fresh start: clear old demo data
    conn.execute("DELETE FROM students WHERE email=?", ("demo@kcc.ac.in",))

    conn.execute(
        "INSERT INTO students (name, email, password_hash) VALUES (?,?,?)",
        ("Demo Student", "demo@kcc.ac.in",
         generate_password_hash("demo123")))
    sid = conn.execute(
        "SELECT student_id FROM students WHERE email=?",
        ("demo@kcc.ac.in",)).fetchone()["student_id"]

    today = date.today()

    subjects = [
        ("Mathematics", 5, 40, (today + timedelta(days=10)).isoformat()),
        ("Data Structures", 4, 25, (today + timedelta(days=17)).isoformat()),
        ("English", 2, 80, None),
    ]
    sub_ids = {}
    for name, diff, prog, exam in subjects:
        cur = conn.execute(
            """INSERT INTO subjects (student_id, subject_name, difficulty, progress, exam_date)
               VALUES (?,?,?,?,?)""", (sid, name, diff, prog, exam))
        sub_ids[name] = cur.lastrowid

    # history for the last 6 days: completed sessions -> streak + week chart
    history = [
        (6, [("Mathematics", 60), ("English", 45)]),
        (5, [("Data Structures", 75)]),
        (4, [("Mathematics", 55), ("Data Structures", 40)]),
        (3, [("English", 50), ("Mathematics", 65)]),
        (2, [("Data Structures", 70), ("English", 35)]),
        (1, [("Mathematics", 80), ("Data Structures", 45)]),
    ]
    for days_ago, sessions in history:
        d = (today - timedelta(days=days_ago)).isoformat()
        conn.execute(
            """INSERT INTO study_availability (student_id, study_date, available_minutes)
               VALUES (?,?,?)""", (sid, d, sum(x[1] for x in sessions)))
        start = 9 * 60
        for name, mins in sessions:
            conn.execute(
                """INSERT INTO study_sessions
                   (student_id, subject_id, session_date, start_time, duration, status)
                   VALUES (?,?,?,?,?,'completed')""",
                (sid, sub_ids[name], d, f"{start//60:02d}:{start%60:02d}", mins))
            start += mins + 10

    # today: availability + generated pending timetable (3 hours)
    conn.execute(
        """INSERT INTO study_availability (student_id, study_date, available_minutes)
           VALUES (?,?,?)""", (sid, today.isoformat(), 180))

    rows = conn.execute(
        "SELECT * FROM subjects WHERE student_id=?", (sid,)).fetchall()
    plan = generate_schedule(rows, 180, today.isoformat())
    for item in plan:
        conn.execute(
            """INSERT INTO study_sessions
               (student_id, subject_id, session_date, start_time, duration, status)
               VALUES (?,?,?,?,?,'pending')""",
            (sid, item["subject_id"], today.isoformat(),
             item["start_time"], item["duration"]))

    conn.commit()
    n_sub = conn.execute("SELECT COUNT(*) c FROM subjects WHERE student_id=?",
                         (sid,)).fetchone()["c"]
    n_sess = conn.execute("SELECT COUNT(*) c FROM study_sessions WHERE student_id=?",
                          (sid,)).fetchone()["c"]
    conn.close()
    print(f"Seeded: demo@kcc.ac.in / demo123 | {n_sub} subjects | {n_sess} sessions")


if __name__ == "__main__":
    seed()
