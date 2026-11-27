"""Smart Study Planner - Flask application entry point.

Authentication works in TWO ways:
1. Normal Flask session cookie (default, used when running on your laptop).
2. URL token fallback (?auth=...) for cookie-blocked environments such as
   sandboxed preview iframes, where browsers reject session cookies.
"""
import os
import secrets
from datetime import date, timedelta, datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db_connection, init_db
from scheduler import generate_schedule, calculate_priority, get_recommendations

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")
app.permanent_session_lifetime = timedelta(days=7)

init_db()

OPEN_ENDPOINTS = {"home", "login", "signup", "logout", "static"}


@app.template_filter("ampm")
def ampm(value):
    """'14:05' -> '02:05 PM' (display only; storage stays 24-hour)."""
    try:
        h, m = map(int, str(value).split(":"))
        suffix = "AM" if h < 12 else "PM"
        h12 = h % 12 or 12
        return f"{h12:02d}:{m:02d} {suffix}"
    except (ValueError, AttributeError):
        return value



def _lookup_token(token):
    """Return student row for a valid auth token, else None."""
    if not token:
        return None
    conn = get_db_connection()
    row = conn.execute(
        """SELECT s.student_id, s.name FROM auth_tokens t
           JOIN students s ON t.student_id = s.student_id
           WHERE t.token=?""", (token,)).fetchone()
    conn.close()
    return row


def _request_token():
    """Extract auth token from URL query or POST form."""
    token = request.args.get("auth")
    if not token and request.method == "POST":
        token = request.form.get("auth")
    return token


def _redirect(endpoint, **values):
    """redirect() that preserves the auth token for cookieless sessions."""
    url = url_for(endpoint, **values)
    token = _request_token() or g.get("token")
    if token:
        url += ("&" if "?" in url else "?") + "auth=" + token
    return redirect(url)


@app.before_request
def check_access():
    """Global access control: session cookie first, auth-token fallback second."""
    ep = request.endpoint
    if ep is None or ep in OPEN_ENDPOINTS:
        return
    if session.get("student_id"):
        return
    row = _lookup_token(_request_token())
    if row:
        session.permanent = True
        session["student_id"] = row["student_id"]
        session["name"] = row["name"]
        g.token = _request_token()
        return
    flash("Please login first.", "warning")
    return redirect(url_for("login"))


def login_required(f):
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "student_id" not in session:
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def get_subjects(student_id):
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT * FROM subjects WHERE student_id=? ORDER BY subject_name",
        (student_id,)).fetchall()
    conn.close()
    return rows


def get_sessions(student_id, day=None):
    conn = get_db_connection()
    if day:
        rows = conn.execute(
            """SELECT s.*, sub.subject_name FROM study_sessions s
               JOIN subjects sub ON s.subject_id = sub.subject_id
               WHERE s.student_id=? AND s.session_date=? ORDER BY s.start_time""",
            (student_id, day)).fetchall()
    else:
        rows = conn.execute(
            """SELECT s.*, sub.subject_name FROM study_sessions s
               JOIN subjects sub ON s.subject_id = sub.subject_id
               WHERE s.student_id=? ORDER BY s.session_date, s.start_time""",
            (student_id,)).fetchall()
    conn.close()
    return rows


# ---------- Home / Landing ----------
@app.route("/")
def home():
    if "student_id" in session:
        token = _request_token()
        url = url_for("dashboard")
        if token:
            url += "?auth=" + token
        return redirect(url)
    return render_template("landing.html")


# ---------- Auth ----------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or not password:
            flash("All fields are required.", "danger")
            return render_template("signup.html")
        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO students (name, email, password_hash) VALUES (?,?,?)",
                (name, email, generate_password_hash(password)))
            conn.commit()
            flash("Account created! Please login.", "success")
            return redirect(url_for("login"))
        except Exception:
            flash("Email already registered.", "danger")
        finally:
            conn.close()
    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM students WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.permanent = True
            session["student_id"] = user["student_id"]
            session["name"] = user["name"]
            # create fallback token (used when cookies are blocked)
            token = secrets.token_urlsafe(24)
            conn.execute(
                "INSERT INTO auth_tokens (token, student_id) VALUES (?,?)",
                (token, user["student_id"]))
            conn.commit()
            conn.close()
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard") + "?auth=" + token)
        conn.close()
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    token = _request_token()
    if token:
        conn = get_db_connection()
        conn.execute("DELETE FROM auth_tokens WHERE token=?", (token,))
        conn.commit()
        conn.close()
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("login", out=1))


# ---------- Dashboard ----------
@app.route("/dashboard")
@login_required
def dashboard():
    sid = session["student_id"]
    subjects = get_subjects(sid)
    today = date.today().isoformat()
    todays = get_sessions(sid, today)
    all_sessions = get_sessions(sid)

    total = len(all_sessions)
    done = sum(1 for s in all_sessions if s["status"] == "completed")
    pending = sum(1 for s in all_sessions if s["status"] == "pending")
    missed = sum(1 for s in all_sessions if s["status"] == "missed")
    focus_minutes = sum(s["duration"] for s in all_sessions if s["status"] == "completed")

    upcoming = sorted([s for s in subjects if s["exam_date"]],
                      key=lambda x: x["exam_date"])[:5]

    # --- weekly focus bars: completed minutes for the last 7 days ---
    week = []
    for i in range(6, -1, -1):
        d = date.today() - timedelta(days=i)
        mins = sum(s["duration"] for s in all_sessions
                   if s["status"] == "completed" and s["session_date"] == d.isoformat())
        week.append({"label": d.strftime("%a"), "minutes": mins})

    # --- streak: consecutive completed days ending today (or yesterday) ---
    done_dates = sorted({s["session_date"] for s in all_sessions
                         if s["status"] == "completed"}, reverse=True)
    streak = 0
    cur = None
    valid_starts = (date.today().isoformat(),
                    (date.today() - timedelta(days=1)).isoformat())
    for dstr in done_dates:
        if cur is None:
            if dstr in valid_starts:
                streak = 1
                cur = date.fromisoformat(dstr)
        else:
            gap = (cur - date.fromisoformat(dstr)).days
            if gap == 1:
                streak += 1
                cur = date.fromisoformat(dstr)
            else:
                break

    # --- greeting by hour ---
    hour = datetime.now().hour
    if hour < 12:
        greeting = "gm ☀️"
    elif hour < 17:
        greeting = "good afternoon 🌤️"
    else:
        greeting = "night owl hours 🦉"

    return render_template("dashboard.html",
                           name=session.get("name", "Student"),
                           greeting=greeting, streak=streak, week=week,
                           subjects=subjects, todays=todays, upcoming=upcoming,
                           total=total, done=done, pending=pending, missed=missed,
                           focus_minutes=focus_minutes)


# ---------- Subjects ----------
@app.route("/subjects", methods=["GET", "POST"])
@login_required
def subjects():
    sid = session["student_id"]
    if request.method == "POST":
        action = request.form.get("action")
        conn = get_db_connection()
        if action == "add":
            conn.execute(
                """INSERT INTO subjects (student_id, subject_name, difficulty, progress, exam_date)
                   VALUES (?,?,?,?,?)""",
                (sid, request.form["subject_name"],
                 int(request.form["difficulty"]),
                 int(request.form["progress"]),
                 request.form.get("exam_date") or None))
            conn.commit()
            flash("Subject added.", "success")
        elif action == "edit":
            conn.execute(
                """UPDATE subjects SET subject_name=?, difficulty=?, progress=?, exam_date=?
                   WHERE subject_id=? AND student_id=?""",
                (request.form["subject_name"], int(request.form["difficulty"]),
                 int(request.form["progress"]),
                 request.form.get("exam_date") or None,
                 int(request.form["subject_id"]), sid))
            conn.commit()
            flash("Subject updated.", "success")
        elif action == "delete":
            conn.execute("DELETE FROM subjects WHERE subject_id=? AND student_id=?",
                         (int(request.form["subject_id"]), sid))
            conn.commit()
            flash("Subject deleted.", "success")
        conn.close()
        return _redirect("subjects")
    return render_template("subjects.html", subjects=get_subjects(sid))


# ---------- Timetable ----------
@app.route("/timetable", methods=["GET", "POST"])
@login_required
def timetable():
    sid = session["student_id"]
    subjects = get_subjects(sid)
    if request.method == "POST":
        study_date = request.form.get("study_date") or date.today().isoformat()
        hours = float(request.form.get("hours", 2))
        available_minutes = int(hours * 60)
        if not subjects:
            flash("Add at least one subject first.", "warning")
            return _redirect("subjects")
        if available_minutes <= 0:
            flash("Enter valid study hours.", "danger")
            return _redirect("timetable")

        conn = get_db_connection()
        conn.execute(
            """INSERT INTO study_availability (student_id, study_date, available_minutes)
               VALUES (?,?,?) ON CONFLICT(student_id, study_date)
               DO UPDATE SET available_minutes=excluded.available_minutes""",
            (sid, study_date, available_minutes))
        # Regenerate: clear old pending sessions for that date
        conn.execute(
            "DELETE FROM study_sessions WHERE student_id=? AND session_date=? AND status='pending'",
            (sid, study_date))
        plan = generate_schedule(subjects, available_minutes, study_date)
        for item in plan:
            conn.execute(
                """INSERT INTO study_sessions
                   (student_id, subject_id, session_date, start_time, duration, status)
                   VALUES (?,?,?,?,?,'pending')""",
                (sid, item["subject_id"], study_date, item["start_time"], item["duration"]))
        conn.commit()
        conn.close()
        flash(f"Timetable generated for {study_date} ({len(plan)} sessions).", "success")
        return _redirect("timetable")

    today = date.today().isoformat()
    todays = get_sessions(sid, today)
    return render_template("timetable.html", subjects=subjects, todays=todays, today=today)


@app.route("/session/<int:session_id>/status", methods=["POST"])
@login_required
def update_session(session_id):
    status = request.form.get("status", "pending")
    if status not in ("pending", "completed", "missed"):
        status = "pending"
    conn = get_db_connection()
    conn.execute("UPDATE study_sessions SET status=? WHERE session_id=? AND student_id=?",
                 (status, session_id, session["student_id"]))
    conn.commit()
    conn.close()
    flash("Session updated.", "success")
    ref = request.referrer
    if ref:
        return redirect(ref)
    return _redirect("dashboard")


# ---------- Calendar / Progress / Assistant / Timer ----------
@app.route("/calendar")
@login_required
def calendar():
    sid = session["student_id"]
    sessions_list = get_sessions(sid)
    by_date = {}
    for s in sessions_list:
        by_date.setdefault(s["session_date"], []).append(s)
    return render_template("calendar.html", by_date=by_date)


@app.route("/progress")
@login_required
def progress():
    sid = session["student_id"]
    subjects = get_subjects(sid)
    all_sessions = get_sessions(sid)
    total = len(all_sessions)
    done = sum(1 for s in all_sessions if s["status"] == "completed")
    pct = round((done / total * 100), 1) if total else 0
    return render_template("progress.html", subjects=subjects,
                           sessions=all_sessions, total=total, done=done, pct=pct)


@app.route("/assistant")
@login_required
def assistant():
    sid = session["student_id"]
    subjects = get_subjects(sid)
    sessions_list = get_sessions(sid)
    recs = get_recommendations(subjects, sessions_list)
    priorities = []
    for s in subjects:
        p, r, u = calculate_priority(s)
        priorities.append({"name": s["subject_name"], "P": p, "R": r, "U": u,
                           "D": s["difficulty"], "progress": s["progress"]})
    priorities.sort(key=lambda x: x["P"], reverse=True)
    return render_template("assistant.html", recs=recs, priorities=priorities)


@app.route("/timer")
@login_required
def timer():
    return render_template("timer.html")


@app.route("/api/progress")
@login_required
def api_progress():
    sid = session["student_id"]
    subjects = get_subjects(sid)
    return jsonify([{"subject": s["subject_name"], "progress": s["progress"]}
                    for s in subjects])


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
