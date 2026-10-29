from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from extensions import db
from models import ADMIN_SESSION_KEY, STUDENT_SESSION_KEY, Admin, Student

auth_bp = Blueprint("auth", __name__)


def _next_student_seq():
    total = Student.query.count() + 1
    return "STU%04d" % total


# ---------------- HOME / ABOUT ----------------
@auth_bp.route("/")
def home():
    return render_template("index.html")


@auth_bp.route("/about")
def about():
    return render_template("about.html")


# ---------------- STUDENT REGISTRATION ----------------
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.form
        full_name = data.get("full_name", "").strip()
        email = data.get("email", "").strip()
        course = data.get("course", "").strip()
        department = data.get("department", "").strip()
        semester = data.get("semester", "").strip()
        password = data.get("password", "")

        if not (full_name and email and course and department and semester and password):
            flash("All fields are required.", "danger")
            return redirect(url_for("auth.register"))

        if Student.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "warning")
            return redirect(url_for("auth.register"))

        student_id = _next_student_seq()
        student = Student(
            full_name=full_name,
            student_id=student_id,
            email=email,
            course=course,
            department=department,
            semester=semester,
        )
        student.set_password(password)
        db.session.add(student)
        db.session.commit()

        # after registration the student captures their face
        return redirect(url_for("auth.capture_face", student_id=student.student_id))

    return render_template("register.html")


# ---------------- FACE CAPTURE STEP (registration) ----------------
@auth_bp.route("/capture-face/<student_id>")
def capture_face(student_id):
    student = Student.query.filter_by(student_id=student_id).first()
    if not student:
        flash("Student record not found.", "danger")
        return redirect(url_for("auth.register"))
    return render_template("capture_face.html", student=student)


# ---------------- STUDENT LOGIN ----------------
@auth_bp.route("/student-login", methods=["GET", "POST"])
def student_login():
    if request.method == "POST":
        sid = request.form.get("student_id", "").strip()
        password = request.form.get("password", "")

        student = Student.query.filter_by(student_id=sid).first()
        if not student or not student.check_password(password):
            flash("Invalid Student ID or Password.", "danger")
            return redirect(url_for("auth.student_login"))

        # If the student has face data, require face verification before login
        if student.has_face_data:
            return render_template("student_login.html", need_face=True, student=student)

        # Otherwise authenticate directly
        session[STUDENT_SESSION_KEY] = student.id
        return redirect(url_for("student.dashboard"))

    return render_template("student_login.html")


@auth_bp.route("/student-login/complete", methods=["POST"])
def student_login_complete():
    """Called by client JS after successful face verification."""
    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id", "").strip()
    student = Student.query.filter_by(student_id=student_id).first()
    if not student:
        return {"ok": False, "error": "Student not found."}

    session[STUDENT_SESSION_KEY] = student.id
    return {"ok": True, "redirect": "/student/dashboard"}


# ---------------- ADMIN LOGIN ----------------
@auth_bp.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = Admin.authenticate(username, password)
        if admin:
            session[ADMIN_SESSION_KEY] = admin.id
            return redirect(url_for("admin.dashboard"))
        flash("Invalid admin credentials.", "danger")
        return redirect(url_for("auth.admin_login"))
    return render_template("admin_login.html")


# ---------------- LOGOUT ----------------
@auth_bp.route("/logout")
def logout():
    session.pop(STUDENT_SESSION_KEY, None)
    session.pop(ADMIN_SESSION_KEY, None)
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.home"))