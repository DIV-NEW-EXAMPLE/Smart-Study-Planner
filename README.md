# 📚 Smart Study Planner – AI-Based Personalized Study Assistant

A web-based study planning application built with **Python Flask + SQLite + HTML/CSS/vanilla JavaScript (pure-CSS charts)**.
It generates a priority-based daily study timetable, tracks progress, gives rule-based study
recommendations, and includes a Pomodoro focus timer.

> Developed by BTech CSE students, KCC Institute of Technology and Management, Greater Noida.

## 👥 Team (Section B10)

| Name | Roll Number |
|---|---|
| Priyanshi | 2504920100462 |
| Tanishk Sharma | 2504920100656 |
| Pranjal Rawat | 2504920100438 |
| Utkarsh Negi | 2504920100685 |
| Tanishq Tyagi | 2504920100660 |

## ✨ Features

1. **Student Registration & Login** – secure password hashing (Werkzeug), session management, logout.
2. **Subject Management** – add / edit / delete subjects with difficulty (1–5), syllabus completion %, exam date.
3. **Automatic Timetable Generator** – priority algorithm `P = 0.4·D + 0.4·R + 0.2·U`, sequential non-overlapping sessions, breaks between sessions, never exceeds available time.
4. **Progress Tracking** – mark sessions completed / pending / missed, study history, subject-wise completion.
5. **Smart Recommendations** – rule-based engine flags low progress, near exams, missed sessions.
6. **Focus Timer** – 25-minute Pomodoro study + 5-minute break.
7. **Dashboard** – today's schedule, upcoming exams, progress bars & weekly focus chart (pure CSS), streak and focus-time stats.

## 🧮 Priority Algorithm

```
P = 0.4·D + 0.4·R + 0.2·U
D = subject difficulty (1–5)
R = remaining syllabus score = (100 − progress) / 20   (0–5)
U = exam urgency: ≤7 days → 5, ≤14 → 4, ≤30 → 3, ≤60 → 2, else 1
```

Example: Maths (D=5, progress 40% → R=3, exam in 10 days → U=4)
P = 0.4·5 + 0.4·3 + 0.2·4 = **4.0** → gets the largest share of study time.

## 🗂️ Project Structure

```
Smart_Study_Planner/
├── app.py                 # Flask routes (auth, dashboard, subjects, timetable, ...)
├── database.py            # SQLite schema + connection helper
├── scheduler.py           # Priority algorithm + recommendations
├── requirements.txt       # Flask, Werkzeug
├── templates/             # Jinja2 HTML pages (login, signup, dashboard, ...)
├── static/css/style.css   # Styling
├── static/js/script.js    # Small frontend helpers
├── database/              # studyplanner.db (auto-created on first run)
└── README.md
```

## 🚀 How to Run

```bash
# 1. Install Python 3.10+ from python.org
# 2. (Optional) create a virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux/Mac

# 3. Install dependencies
pip install -r requirements.txt

# 4. (Optional) load demo data - demo@kcc.ac.in / demo123 with sample subjects & sessions
python seed_demo.py

# 5. Run the app (database auto-creates)
python app.py

# 5. Open http://127.0.0.1:5000 in your browser
```

## 🧪 Quick Test Checklist

- [x] Signup with a new email → redirected to login
- [x] Login → dashboard with welcome message
- [x] Add 2–3 subjects with different difficulty/progress/exam dates
- [x] Generate timetable → sessions appear, high-priority subject gets most time
- [x] Mark a session completed → progress and focus time update
- [x] Assistant page shows recommendations and priority table
- [x] Pomodoro timer counts down 25:00

## 🔒 Security Notes

- Passwords are stored as **hashes** (`werkzeug.security`), never plain text.
- All queries use **parameterised statements** (no SQL injection).
- Routes are protected by a `login_required` decorator; every DB query is scoped to the logged-in student.

## 🔭 Future Scope

- ML-based recommendation tuning (scikit-learn) once enough real usage data exists.
- Weekly auto-generated timetables, email/WhatsApp reminders, Google Calendar sync.
- Mobile app version, light-mode toggle, multi-language UI.
