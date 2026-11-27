"""Priority-based timetable generator.

Formula: P = 0.4*D + 0.4*R + 0.2*U
  D = difficulty (1-5)
  R = remaining syllabus score = (100 - progress) / 20  (0-5)
  U = urgency score based on days to exam (1-5)

Example:
  Maths: D=5, progress=40 -> R=3.0, exam in 10 days -> U=4
         P = 0.4*5 + 0.4*3.0 + 0.2*4 = 2.0 + 1.2 + 0.8 = 4.0
  English: D=2, progress=80 -> R=1.0, exam in 60 days -> U=2
         P = 0.4*2 + 0.4*1.0 + 0.2*2 = 0.8 + 0.4 + 0.4 = 1.6
  Maths gets more time than English. Correct.
"""
from datetime import datetime, date


def urgency_score(exam_date_str):
    """Return 1-5 urgency based on days remaining until exam."""
    if not exam_date_str:
        return 1
    try:
        exam = datetime.strptime(exam_date_str, "%Y-%m-%d").date()
    except ValueError:
        return 1
    days = (exam - date.today()).days
    if days < 0:
        return 1
    if days <= 7:
        return 5
    if days <= 14:
        return 4
    if days <= 30:
        return 3
    if days <= 60:
        return 2
    return 1


def calculate_priority(subject):
    """subject: dict/Row with difficulty, progress, exam_date."""
    D = int(subject["difficulty"])
    progress = int(subject["progress"])
    R = (100 - progress) / 20.0
    U = urgency_score(subject["exam_date"])
    P = 0.4 * D + 0.4 * R + 0.2 * U
    return round(P, 2), round(R, 2), U


def _to_minutes(t):
    h, m = map(int, t.split(":"))
    return h * 60 + m


def _to_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def generate_schedule(subjects, available_minutes, study_date, start_hour=9):
    """Allocate available_minutes across subjects by priority.

    Returns list of dicts: {subject_id, subject_name, start_time, duration, priority}
    Rules:
      - sessions never overlap and total study time never exceeds available_minutes
      - minimum 25 min per scheduled subject; if available/num_subjects < 25,
        keep only the top-N highest-priority subjects that fit at >= 25 min each
      - sessions are sequential from start_hour (10-min breaks sit BETWEEN
        sessions and never consume study minutes)
    """
    if not subjects or available_minutes <= 0:
        return []

    scored = []
    for s in subjects:
        p, r, u = calculate_priority(s)
        scored.append({
            "subject_id": s["subject_id"],
            "subject_name": s["subject_name"],
            "priority": p, "R": r, "U": u,
        })
    scored.sort(key=lambda x: x["priority"], reverse=True)

    # Top-N fallback: if time cannot give every subject >= 25 min,
    # schedule only the N highest-priority subjects (N = available // 25).
    max_fit = max(1, available_minutes // 25)
    if len(scored) > max_fit:
        scored = scored[:max_fit]

    total_priority = sum(x["priority"] for x in scored) or 1

    # Proportional allocation, then enforce minimum 25 min if possible
    allocations = []
    for x in scored:
        mins = int(round(available_minutes * x["priority"] / total_priority))
        allocations.append({**x, "duration": mins})

    # Adjust rounding so sum == available_minutes
    diff = available_minutes - sum(a["duration"] for a in allocations)
    if allocations:
        allocations[0]["duration"] += diff

    # Enforce minimum 25 min: if any < 25 and total allows, borrow from largest
    for a in allocations:
        if a["duration"] < 25 and available_minutes >= 25 * len(allocations):
            need = 25 - a["duration"]
            largest = max(allocations, key=lambda y: y["duration"])
            if largest["duration"] - need >= 25:
                largest["duration"] -= need
                a["duration"] = 25

    # Drop zero/negative allocations, build sequential non-overlapping sessions
    sessions = []
    cursor = start_hour * 60
    for a in allocations:
        if a["duration"] <= 0:
            continue
        start = _to_time(cursor)
        sessions.append({
            "subject_id": a["subject_id"],
            "subject_name": a["subject_name"],
            "start_time": start,
            "duration": a["duration"],
            "priority": a["priority"],
        })
        cursor += a["duration"]
        # 10-minute break between sessions (not counted in study time,
        # but keeps schedule realistic; break does not consume available_minutes)
        cursor += 10

    return sessions


def get_recommendations(subjects, sessions):
    """Rule-based smart recommendations (no ML claimed)."""
    recs = []
    for s in subjects:
        p, r, u = calculate_priority(s)
        if int(s["progress"]) < 40:
            recs.append(f"Low progress in {s['subject_name']} ({s['progress']}%). "
                        f"Add extra daily sessions — priority score {p}.")
        if u >= 4:
            recs.append(f"Exam for {s['subject_name']} is near (urgency {u}/5). "
                        f"Schedule revision sessions before the exam date.")
        if int(s["difficulty"]) >= 4 and int(s["progress"]) < 60:
            recs.append(f"{s['subject_name']} is difficult (level {s['difficulty']}/5). "
                        f"Use short focused slots with breaks.")
    missed = [x for x in sessions if x["status"] == "missed"]
    if missed:
        recs.append(f"You missed {len(missed)} session(s). Future timetables will "
                    f"re-prioritise unfinished subjects — regenerate your timetable.")
    if not recs:
        recs.append("Great consistency! Keep following your timetable and revise weekly.")
    return recs
