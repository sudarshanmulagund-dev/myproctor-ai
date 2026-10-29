from flask import Blueprint, redirect, render_template, request, send_file, session, url_for

from extensions import db
from models import Exam, ExamAttempt, Student, Violation
from reports.excel_report import results_excel
from reports.pdf_report import attempt_pdf
from routes import current_student_id, login_required

student_bp = Blueprint("student", __name__, url_prefix="/student")


def _current():
    return Student.query.get(current_student_id())


@student_bp.route("/dashboard")
@login_required
def dashboard():
    student = _current()
    available_exams = Exam.query.filter_by(status="active").all()
    attempts = ExamAttempt.query.filter_by(student_id=student.id)\
        .order_by(ExamAttempt.started_at.desc()).limit(10).all()
    return render_template("student/dashboard.html", student=student,
                           exams=available_exams, attempts=attempts)


@student_bp.route("/profile")
@login_required
def profile():
    student = _current()
    return render_template("student/profile.html", student=student)


# ---------------- PRE-EXAM RULES ----------------
@student_bp.route("/pre-exam/<int:exam_id>")
@login_required
def pre_exam(exam_id):
    student = _current()
    exam = Exam.query.get_or_404(exam_id)
    return render_template("student/pre_exam.html", exam=exam, student=student)


# ---------------- EXAM PAGE ----------------
@student_bp.route("/exam/<int:attempt_id>")
@login_required
def exam(attempt_id):
    student = _current()
    attempt = ExamAttempt.query.get_or_404(attempt_id)
    if attempt.student_id != student.id:
        return redirect(url_for("student.dashboard"))
    exam = Exam.query.get(attempt.exam_id)
    return render_template("student/exam.html", exam=exam, attempt=attempt, student=student)


# ---------------- RESULTS LIST ----------------
@student_bp.route("/results")
@login_required
def results_list():
    student = _current()
    attempts = ExamAttempt.query.filter_by(student_id=student.id)\
        .order_by(ExamAttempt.started_at.desc()).all()
    return render_template("student/results_list.html", attempts=attempts, student=student)


@student_bp.route("/result/<int:attempt_id>")
@login_required
def result(attempt_id):
    student = _current()
    attempt = ExamAttempt.query.get_or_404(attempt_id)
    if attempt.student_id != student.id:
        return redirect(url_for("student.dashboard"))
    exam = Exam.query.get(attempt.exam_id)
    violations = Violation.query.filter_by(attempt_id=attempt.id).all()
    return render_template("student/result.html", attempt=attempt, exam=exam,
                           violations=violations, student=student)


@student_bp.route("/behaviour/<int:attempt_id>")
@login_required
def behaviour(attempt_id):
    student = _current()
    attempt = ExamAttempt.query.get_or_404(attempt_id)
    if attempt.student_id != student.id:
        return redirect(url_for("student.dashboard"))
    violations = Violation.query.filter_by(attempt_id=attempt.id)\
        .order_by(Violation.timestamp.asc()).all()
    exam = Exam.query.get(attempt.exam_id)
    return render_template("student/behaviour.html", attempt=attempt,
                           violations=violations, exam=exam, student=student)


# ---------------- REPORTS (student) ----------------
@student_bp.route("/result/<int:attempt_id>/pdf")
@login_required
def result_pdf(attempt_id):
    student = _current()
    attempt = ExamAttempt.query.get_or_404(attempt_id)
    if attempt.student_id != student.id:
        return redirect(url_for("student.dashboard"))
    exam = Exam.query.get(attempt.exam_id)
    buf = attempt_pdf(attempt, exam)
    filename = "result_%s.pdf" % attempt.id
    return send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name=filename)


@student_bp.route("/result/<int:attempt_id>/excel")
@login_required
def result_excel(attempt_id):
    student = _current()
    attempt = ExamAttempt.query.get_or_404(attempt_id)
    if attempt.student_id != student.id:
        return redirect(url_for("student.dashboard"))
    exam = Exam.query.get(attempt.exam_id)
    rows = [[student.student_id, student.full_name, exam.title, attempt.score,
             "%.2f%%" % attempt.percentage,
             "PASS" if attempt.passed else "FAIL",
             attempt.behaviour_status, attempt.cheating_score, attempt.status]]
    buf = results_excel(rows)
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name="result_%d.xlsx" % attempt.id)