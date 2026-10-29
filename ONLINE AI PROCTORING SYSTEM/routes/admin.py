from flask import (Blueprint, flash, redirect, render_template, request, send_file,
                   session, url_for)

from extensions import db
from models import (Answer, Exam, ExamAttempt, Question, Student, Violation)
from reports.excel_report import results_excel, violations_excel
from reports.pdf_report import attempt_pdf, violation_log_pdf
from routes import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _redirect_admin():
    return redirect(url_for("admin.dashboard"))


# ---------------- DASHBOARD ----------------
@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    return render_template("admin/dashboard.html",
                           students=Student.query.count(),
                           exams=Exam.query.count(),
                           attempts=ExamAttempt.query.count(),
                           violations=Violation.query.count())


# ---------------- STUDENTS ----------------
@admin_bp.route("/students")
@admin_required
def students():
    search_query = request.args.get("search", "").strip()
    branch_filter = request.args.get("branch", "").strip()
    semester_filter = request.args.get("semester", "").strip()
    
    query = Student.query
    
    if branch_filter:
        query = query.filter(Student.department == branch_filter)
    
    if semester_filter:
        query = query.filter(Student.semester == semester_filter)
    
    if search_query:
        query = query.filter(
            (Student.full_name.ilike(f"%{search_query}%")) |
            (Student.student_id.ilike(f"%{search_query}%")) |
            (Student.email.ilike(f"%{search_query}%"))
        )
    
    all_students = query.order_by(Student.created_at.desc()).all()
    
    # Group students by branch and semester for folder view
    branch_semester_groups = {}
    for student in all_students:
        branch = student.department or 'Other'
        semester = student.semester or 'Unknown'
        
        if branch not in branch_semester_groups:
            branch_semester_groups[branch] = {}
        if semester not in branch_semester_groups[branch]:
            branch_semester_groups[branch][semester] = []
        
        branch_semester_groups[branch][semester].append(student)
    
    # Get unique branches and semesters for filters
    all_branches = sorted([s.department for s in Student.query.with_entities(Student.department).distinct().all() if s.department])
    
    # Sort semesters numerically
    all_semesters_raw = [s.semester for s in Student.query.with_entities(Student.semester).distinct().all() if s.semester]
    all_semesters = sorted(all_semesters_raw, key=lambda x: int(''.join(filter(str.isdigit, x))) if any(c.isdigit() for c in x) else 0)
    
    return render_template("admin/students.html", students=all_students, 
                           branches=all_branches, semesters=all_semesters,
                           selected_branch=branch_filter, selected_semester=semester_filter,
                           search_query=search_query, branch_semester_groups=branch_semester_groups)


@admin_bp.route("/students/branch/<branch>")
@admin_required
def students_branch(branch):
    all_students = Student.query.filter_by(department=branch).order_by(Student.created_at.desc()).all()
    
    # Group students by semester
    semester_groups = {}
    for student in all_students:
        semester = student.semester or 'Unknown'
        
        if semester not in semester_groups:
            semester_groups[semester] = []
        
        semester_groups[semester].append(student)
    
    return render_template("admin/students_branch.html", branch=branch, semester_groups=semester_groups)


@admin_bp.route("/students/add", methods=["GET", "POST"])
@admin_required
def student_add():
    if request.method == "POST":
        data = request.form
        email = data.get("email", "").strip()
        if not email or Student.query.filter_by(email=email).first():
            flash("A student with that email already exists.", "warning")
            return render_template("admin/student_form.html", student=None)
        from routes.auth import _next_student_seq
        s = Student(full_name=data.get("full_name"), student_id=_next_student_seq(),
                    email=email, course=data.get("course"),
                    department=data.get("department"), semester=data.get("semester"))
        s.set_password(data.get("password") or "student123")
        db.session.add(s)
        db.session.commit()
        flash("Student %s added." % s.student_id, "success")
        return redirect(url_for("admin.students"))
    return render_template("admin/student_form.html", student=None)


@admin_bp.route("/students/edit/<int:student_id>", methods=["GET", "POST"])
@admin_required
def student_edit(student_id):
    student = Student.query.get_or_404(student_id)
    if request.method == "POST":
        data = request.form
        student.full_name = data.get("full_name", student.full_name)
        student.email = data.get("email", student.email)
        student.course = data.get("course", student.course)
        student.department = data.get("department", student.department)
        student.semester = data.get("semester", student.semester)
        if data.get("password"):
            student.set_password(data.get("password"))
        db.session.commit()
        flash("Student updated.", "success")
        return redirect(url_for("admin.students"))
    return render_template("admin/student_form.html", student=student)


@admin_bp.route("/students/delete/<int:student_id>", methods=["POST"])
@admin_required
def student_delete(student_id):
    student = Student.query.get_or_404(student_id)
    db.session.delete(student)
    db.session.commit()
    flash("Student deleted.", "success")
    return redirect(url_for("admin.students"))


# ---------------- EXAMS ----------------
@admin_bp.route("/exams")
@admin_required
def exams():
    all_exams = Exam.query.order_by(Exam.created_at.desc()).all()
    return render_template("admin/exams.html", exams=all_exams)


@admin_bp.route("/exams/add", methods=["GET", "POST"])
@admin_required
def exam_add():
    if request.method == "POST":
        e = Exam(title=request.form.get("title"), course=request.form.get("course"),
                 department=request.form.get("department"),
                 semester=request.form.get("semester"),
                 duration_minutes=int(request.form.get("duration_minutes") or 30),
                 description=request.form.get("description", ""))
        db.session.add(e)
        db.session.commit()
        flash("Exam created. Add questions to it now.", "success")
        return redirect(url_for("admin.exam_questions", exam_id=e.id))
    return render_template("admin/exam_form.html", exam=None)


@admin_bp.route("/exams/edit/<int:exam_id>", methods=["GET", "POST"])
@admin_required
def exam_edit(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if request.method == "POST":
        exam.title = request.form.get("title", exam.title)
        exam.course = request.form.get("course", exam.course)
        exam.department = request.form.get("department", exam.department)
        exam.semester = request.form.get("semester", exam.semester)
        exam.duration_minutes = int(request.form.get("duration_minutes") or exam.duration_minutes)
        exam.description = request.form.get("description", exam.description)
        exam.status = request.form.get("status", "active")
        db.session.commit()
        flash("Exam updated.", "success")
        return redirect(url_for("admin.exams"))
    return render_template("admin/exam_form.html", exam=exam)


@admin_bp.route("/exams/delete/<int:exam_id>", methods=["POST"])
@admin_required
def exam_delete(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    db.session.delete(exam)
    db.session.commit()
    flash("Exam deleted.", "success")
    return redirect(url_for("admin.exams"))


# ---------------- QUESTIONS ----------------
@admin_bp.route("/exams/<int:exam_id>/questions")
@admin_required
def exam_questions(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    return render_template("admin/questions.html", exam=exam)


@admin_bp.route("/exams/<int:exam_id>/questions/add", methods=["POST"])
@admin_required
def question_add(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    q = Question(exam_id=exam.id,
                 text=request.form.get("text", ""),
                 option_a=request.form.get("option_a", ""),
                 option_b=request.form.get("option_b", ""),
                 option_c=request.form.get("option_c", ""),
                 option_d=request.form.get("option_d", ""),
                 correct_option=request.form.get("correct_option", "A"),
                 marks=float(request.form.get("marks") or 1))
    db.session.add(q)
    db.session.commit()
    flash("Question added.", "success")
    return redirect(url_for("admin.exam_questions", exam_id=exam.id))


@admin_bp.route("/questions/edit/<int:question_id>", methods=["POST"])
@admin_required
def question_edit(question_id):
    q = Question.query.get_or_404(question_id)
    q.text = request.form.get("text", q.text)
    q.option_a = request.form.get("option_a", q.option_a)
    q.option_b = request.form.get("option_b", q.option_b)
    q.option_c = request.form.get("option_c", q.option_c)
    q.option_d = request.form.get("option_d", q.option_d)
    q.correct_option = request.form.get("correct_option", q.correct_option)
    q.marks = float(request.form.get("marks") or q.marks)
    db.session.commit()
    flash("Question updated.", "success")
    return redirect(url_for("admin.exam_questions", exam_id=q.exam_id))


@admin_bp.route("/questions/<int:question_id>/delete", methods=["POST"])
@admin_required
def question_delete(question_id):
    q = Question.query.get_or_404(question_id)
    exam_id = q.exam_id
    db.session.delete(q)
    db.session.commit()
    flash("Question deleted.", "success")
    return redirect(url_for("admin.exam_questions", exam_id=exam_id))


# ---------------- RESULTS ----------------
@admin_bp.route("/results")
@admin_required
def results():
    attempts = ExamAttempt.query.order_by(ExamAttempt.started_at.desc()).all()
    return render_template("admin/results.html", attempts=attempts)


# ---------------- SUSPICIOUS LOGS ----------------
# ---------------- SUSPICIOUS LOGS ----------------
@admin_bp.route("/logs")
@admin_required
def logs():
    """
    Organize suspicious activities as:

    Student
        └── Exam
              └── All Activities

    Each student's activities are separated by exam.
    """
    all_violations = (
        Violation.query
        .join(ExamAttempt, Violation.attempt_id == ExamAttempt.id)
        .order_by(Violation.timestamp.desc())
        .all()
    )

    # Group by student -> exam
    grouped = {}

    for violation in all_violations:
        attempt = violation.attempt
        if not attempt or not attempt.student or not attempt.exam:
            continue

        student = attempt.student
        exam = attempt.exam

        student_key = student.id
        exam_key = exam.id

        if student_key not in grouped:
            grouped[student_key] = {
                "student": student,
                "exams": {}
            }

        if exam_key not in grouped[student_key]["exams"]:
            grouped[student_key]["exams"][exam_key] = {
                "exam": exam,
                "attempts": [],
                "violations": []
            }

        exam_group = grouped[student_key]["exams"][exam_key]

        # Keep each attempt only once
        if attempt not in exam_group["attempts"]:
            exam_group["attempts"].append(attempt)

        exam_group["violations"].append(violation)

    # Convert dictionaries into lists for Jinja
    student_groups = []

    for student_data in grouped.values():
        student_groups.append({
            "student": student_data["student"],
            "exams": list(student_data["exams"].values())
        })

    return render_template(
        "admin/logs.html",
        student_groups=student_groups
    )

# ---------------- ANALYTICS ----------------
@admin_bp.route("/analytics")
@admin_required
def analytics():
    return render_template("admin/analytics.html")


# ---------------- REPORTS ----------------
@admin_bp.route("/report/pdf/<int:attempt_id>")
@admin_required
def report_pdf(attempt_id):
    attempt = ExamAttempt.query.get_or_404(attempt_id)
    exam = Exam.query.get(attempt.exam_id)
    from flask import send_file
    buf = attempt_pdf(attempt, exam)
    return send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name="report_attempt_%d.pdf" % attempt.id)


@admin_bp.route("/report/pdf/logs")
@admin_required
def report_pdf_logs():
    rows = []
    for v in Violation.query.order_by(Violation.timestamp.desc()).all():
        att = v.attempt
        st = att.student if att else None
        ex = Exam.query.get(att.exam_id) if att else None
        rows.append({
            "student_id": st.student_id if st else "-",
            "student_name": st.full_name if st else "-",
            "exam_title": ex.title if ex else "-",
            "type": v.violation_type,
            "message": v.message,
            "severity": v.severity,
            "timestamp": v.timestamp,
        })
    from flask import send_file
    buf = violation_log_pdf(rows)
    return send_file(buf, mimetype="application/pdf", as_attachment=True,
                     download_name="suspicious_logs.pdf")


@admin_bp.route("/report/excel/results")
@admin_required
def report_excel_results():
    from flask import send_file
    rows = []
    for att in ExamAttempt.query.order_by(ExamAttempt.started_at.desc()).all():
        ex = Exam.query.get(att.exam_id)
        rows.append([att.student.student_id, att.student.full_name, ex.title if ex else "-",
                     att.score, "%.2f%%" % att.percentage,
                     "PASS" if att.passed else "FAIL", att.behaviour_status,
                     att.cheating_score, att.status])
    buf = results_excel(rows)
    return send_file(buf,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name="all_results.xlsx")


@admin_bp.route("/report/excel/logs")
@admin_required
def report_excel_logs():
    from flask import send_file
    rows = []
    for v in Violation.query.order_by(Violation.timestamp.desc()).all():
        att = v.attempt
        st = att.student if att else None
        ex = Exam.query.get(att.exam_id) if att else None
        rows.append([st.student_id if st else "-", st.full_name if st else "-",
                     ex.title if ex else "-", v.violation_type,
                     v.message, v.severity, v.timestamp.strftime("%Y-%m-%d %H:%M") if v.timestamp else "-",
                     v.weight])
    buf = violations_excel(rows)
    return send_file(buf,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name="suspicious_logs.xlsx")