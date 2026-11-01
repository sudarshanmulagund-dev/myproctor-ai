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
    from flask import session
    from models import Organization
    student = _current()
    
    # Filter exams by exam code if provided in session
    exam_code = session.get("exam_code")
    if exam_code:
        available_exams = Exam.query.filter_by(status="active", exam_code=exam_code).all()
        college_exams = []
        company_exams = []
    elif student.organization_id:
        # Filter by organization if no exam code but student has organization
        available_exams = Exam.query.filter_by(status="active", organization_id=student.organization_id).all()
        # Separate by organization type
        org = Organization.query.get(student.organization_id)
        if org and org.org_type == "College":
            college_exams = available_exams
            company_exams = []
        elif org and org.org_type == "Company":
            college_exams = []
            company_exams = available_exams
        else:
            college_exams = available_exams
            company_exams = []
    else:
        # Show all active exams if no code and no organization
        available_exams = Exam.query.filter_by(status="active").all()
        # Separate by organization type
        college_exams = []
        company_exams = []
        for exam in available_exams:
            if exam.organization_id:
                org = Organization.query.get(exam.organization_id)
                if org and org.org_type == "College":
                    college_exams.append(exam)
                elif org and org.org_type == "Company":
                    company_exams.append(exam)
                else:
                    college_exams.append(exam)  # Default to college
            else:
                college_exams.append(exam)  # Admin exams default to college
    
    # Filter exams by student's department and semester - only show exams matching student's department and semester
    if student.department:
        college_exams = [exam for exam in college_exams if exam.department == student.department]
        company_exams = [exam for exam in company_exams if exam.department == student.department]
    
    if student.semester:
        college_exams = [exam for exam in college_exams if exam.semester == student.semester]
        company_exams = [exam for exam in company_exams if exam.semester == student.semester]
    
    attempts = ExamAttempt.query.filter_by(student_id=student.id)\
        .order_by(ExamAttempt.started_at.desc()).limit(10).all()

    # Build shortlist lookup for this student
    from models import Shortlist
    shortlists = Shortlist.query.filter(
        (Shortlist.student_id == student.id) |
        (Shortlist.student_usn == student.student_id)
    ).all()
    shortlist_map = {}
    for sl in shortlists:
        shortlist_map[sl.organization_id] = sl.reason  # None key for admin shortlist

    # Build attempt usage map: exam_id -> count of finished attempts
    all_exams_shown = list(college_exams) + list(company_exams)
    attempt_counts = {}
    for e in all_exams_shown:
        attempt_counts[e.id] = ExamAttempt.query.filter(
            ExamAttempt.student_id == student.id,
            ExamAttempt.exam_id == e.id,
            ExamAttempt.status.in_(["completed", "cancelled"])
        ).count()

    return render_template("student/dashboard.html", student=student,
                           college_exams=college_exams, company_exams=company_exams,
                           attempts=attempts, attempt_counts=attempt_counts,
                           shortlist_map=shortlist_map)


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


# ---------------- ACTIVITY LOGS ----------------
@student_bp.route("/activity-logs")
@login_required
def activity_logs():
    student = _current()
    # Get all violations for this student across all attempts
    violations = Violation.query.join(ExamAttempt)\
        .filter(ExamAttempt.student_id == student.id)\
        .order_by(Violation.timestamp.desc()).all()
    return render_template("student/activity_logs.html", violations=violations, student=student)


# ---------------- FAILED EXAMS ----------------
@student_bp.route("/failed-exams")
@login_required
def failed_exams():
    student = _current()
    # Get all failed attempts for this student
    failed_attempts = ExamAttempt.query.filter_by(student_id=student.id, passed=False)\
        .order_by(ExamAttempt.started_at.desc()).all()
    return render_template("student/failed_exams.html", attempts=failed_attempts, student=student)