from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from extensions import db
from models import Exam, ExamAttempt, Question, Shortlist, Student, Violation
from routes import current_organization_id, organization_required

organization_bp = Blueprint("organization", __name__, url_prefix="/organization")


def _current():
    from models import Organization
    return Organization.query.get(current_organization_id())


# ---------------- DASHBOARD ----------------
@organization_bp.route("/dashboard")
@organization_required
def dashboard():
    from models import Organization
    org = _current()
    exams = Exam.query.filter_by(organization_id=org.id).order_by(Exam.created_at.desc()).all()
    students = Student.query.filter_by(organization_id=org.id).count()
    attempts = ExamAttempt.query.join(Exam).filter(Exam.organization_id == org.id).count()
    violations = Violation.query.join(ExamAttempt).join(Exam).filter(Exam.organization_id == org.id).count()
    return render_template("organization/dashboard.html", org=org, exams=exams,
                           students=students, attempts=attempts, violations=violations)


# ---------------- EXAMS ----------------
@organization_bp.route("/exams")
@organization_required
def exams():
    org = _current()
    all_exams = Exam.query.filter_by(organization_id=org.id).order_by(Exam.created_at.desc()).all()
    return render_template("organization/exams.html", exams=all_exams, org=org)


def _generate_exam_code():
    """Generate a unique 6-character exam code."""
    import random
    import string
    while True:
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        if not Exam.query.filter_by(exam_code=code).first():
            return code


def _parse_dt(value):
    """Parse a datetime-local string (YYYY-MM-DDTHH:MM) into a datetime object or None."""
    from datetime import datetime
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except (ValueError, TypeError):
        return None


@organization_bp.route("/exams/add", methods=["GET", "POST"])
@organization_required
def exam_add():
    org = _current()
    if request.method == "POST":
        exam_code = request.form.get("exam_code", "").strip()
        
        # Auto-generate exam code if not provided
        if not exam_code:
            exam_code = _generate_exam_code()
        
        # Check if exam code already exists
        if Exam.query.filter_by(exam_code=exam_code.upper()).first():
            flash("An exam with this code already exists. Please use a different code.", "danger")
            return render_template("organization/exam_form.html", exam=None, org=org)
        
        e = Exam(title=request.form.get("title"),
                 subject=request.form.get("subject", "").strip(),
                 course=request.form.get("course"),
                 department=request.form.get("department"),
                 semester=request.form.get("semester"),
                 exam_type=request.form.get("exam_type", "Internal Assessment"),
                 duration_minutes=int(request.form.get("duration_minutes") or 30),
                 description=request.form.get("description", ""),
                 exam_code=exam_code.upper(),
                 organization_id=org.id,
                 status=request.form.get("status", "active"),
                 max_attempts=int(request.form.get("max_attempts") or 3),
                 start_date=_parse_dt(request.form.get("start_date")),
                 end_date=_parse_dt(request.form.get("end_date")))
        db.session.add(e)
        db.session.commit()
        flash(f"Exam created with code: {exam_code}. Add questions to it now.", "success")
        return redirect(url_for("organization.exam_questions", exam_id=e.id))
    return render_template("organization/exam_form.html", exam=None, org=org)


@organization_bp.route("/exams/edit/<int:exam_id>", methods=["GET", "POST"])
@organization_required
def exam_edit(exam_id):
    org = _current()
    exam = Exam.query.get_or_404(exam_id)
    
    # Only allow editing own exams
    if exam.organization_id != org.id:
        flash("You can only edit your own exams.", "danger")
        return redirect(url_for("organization.exams"))
    
    if request.method == "POST":
        exam_code = request.form.get("exam_code", "").strip()
        
        # Check if exam code already exists (excluding this exam)
        existing = Exam.query.filter_by(exam_code=exam_code.upper()).first()
        if existing and existing.id != exam.id:
            flash("An exam with this code already exists. Please use a different code.", "danger")
            return render_template("organization/exam_form.html", exam=exam, org=org)
        
        exam.title = request.form.get("title")
        exam.subject = request.form.get("subject", "").strip()
        exam.course = request.form.get("course")
        exam.department = request.form.get("department")
        exam.semester = request.form.get("semester")
        exam.duration_minutes = int(request.form.get("duration_minutes") or 30)
        exam.description = request.form.get("description", "")
        exam.exam_code = exam_code.upper() if exam_code else exam.exam_code
        exam.exam_type = request.form.get("exam_type", exam.exam_type or "Internal Assessment")
        exam.status = request.form.get("status", "active")
        exam.max_attempts = int(request.form.get("max_attempts") or 3)
        exam.start_date = _parse_dt(request.form.get("start_date"))
        exam.end_date = _parse_dt(request.form.get("end_date"))
        db.session.commit()
        flash("Exam updated.", "success")
        return redirect(url_for("organization.exams"))
    return render_template("organization/exam_form.html", exam=exam, org=org)


@organization_bp.route("/exams/delete/<int:exam_id>", methods=["POST"])
@organization_required
def exam_delete(exam_id):
    org = _current()
    exam = Exam.query.get_or_404(exam_id)
    
    # Only allow deleting own exams
    if exam.organization_id != org.id:
        flash("You can only delete your own exams.", "danger")
        return redirect(url_for("organization.exams"))
    
    db.session.delete(exam)
    db.session.commit()
    flash("Exam deleted.", "success")
    return redirect(url_for("organization.exams"))


@organization_bp.route("/exams/<int:exam_id>/questions")
@organization_required
def exam_questions(exam_id):
    org = _current()
    exam = Exam.query.get_or_404(exam_id)
    
    # Only allow viewing own exams
    if exam.organization_id != org.id:
        flash("You can only view questions for your own exams.", "danger")
        return redirect(url_for("organization.exams"))
    
    questions = Question.query.filter_by(exam_id=exam.id).order_by(Question.id).all()
    return render_template("organization/exam_questions.html", exam=exam, questions=questions, org=org)


@organization_bp.route("/exams/<int:exam_id>/questions/add", methods=["POST"])
@organization_required
def question_add(exam_id):
    org = _current()
    exam = Exam.query.get_or_404(exam_id)
    
    # Only allow adding questions to own exams
    if exam.organization_id != org.id:
        flash("You can only add questions to your own exams.", "danger")
        return redirect(url_for("organization.exams"))
    
    q = Question(
        exam_id=exam.id,
        text=request.form.get("text"),
        option_a=request.form.get("option_a"),
        option_b=request.form.get("option_b"),
        option_c=request.form.get("option_c"),
        option_d=request.form.get("option_d"),
        correct_option=request.form.get("correct_option"),
        marks=int(request.form.get("marks", 1))
    )
    db.session.add(q)
    db.session.commit()
    flash("Question added.", "success")
    return redirect(url_for("organization.exam_questions", exam_id=exam_id))


@organization_bp.route("/questions/<int:question_id>/delete", methods=["POST"])
@organization_required
def question_delete(question_id):
    org = _current()
    question = Question.query.get_or_404(question_id)
    exam = Exam.query.get_or_404(question.exam_id)
    
    # Only allow deleting questions from own exams
    if exam.organization_id != org.id:
        flash("You can only delete questions from your own exams.", "danger")
        return redirect(url_for("organization.exams"))
    
    db.session.delete(question)
    db.session.commit()
    flash("Question deleted.", "success")
    return redirect(url_for("organization.exam_questions", exam_id=exam.id))


# ---------------- RESULTS ----------------
@organization_bp.route("/results")
@organization_required
def results():
    from models import Organization
    org = _current()
    attempts = ExamAttempt.query.join(Exam).filter(Exam.organization_id == org.id)\
        .order_by(ExamAttempt.started_at.desc()).all()
    return render_template("organization/results.html", attempts=attempts, org=org)


# ---------------- LOGS ----------------
@organization_bp.route("/logs")
@organization_required
def logs():
    from models import Organization
    org = _current()
    all_violations = Violation.query.join(ExamAttempt).join(Exam)\
        .filter(Exam.organization_id == org.id)\
        .order_by(Violation.timestamp.desc()).all()

    grouped = {}
    for violation in all_violations:
        attempt = violation.attempt
        if not attempt or not attempt.student or not attempt.exam:
            continue
        student = attempt.student
        exam = attempt.exam

        if student.id not in grouped:
            grouped[student.id] = {
                "student": student,
                "exams": {}
            }

        if exam.id not in grouped[student.id]["exams"]:
            grouped[student.id]["exams"][exam.id] = {
                "exam": exam,
                "violations": []
            }

        grouped[student.id]["exams"][exam.id]["violations"].append(violation)

    student_groups = []
    for student_data in grouped.values():
        student_groups.append({
            "student": student_data["student"],
            "exams": list(student_data["exams"].values())
        })

    return render_template("organization/logs.html", student_groups=student_groups, org=org)


# ---------------- SHORTLIST MANAGEMENT ----------------
@organization_bp.route("/shortlist")
@organization_required
def shortlist():
    from models import Organization
    org = _current()
    all_shortlists = Shortlist.query.filter_by(organization_id=org.id)\
        .order_by(Shortlist.created_at.desc()).all()
    return render_template("organization/shortlist.html", shortlists=all_shortlists, org=org)


@organization_bp.route("/shortlist/upload", methods=["POST"])
@organization_required
def shortlist_upload():
    from flask import request
    file = request.files.get("file")
    org = _current()
    
    if not file:
        flash("Please select a file to upload.", "danger")
        return redirect(url_for("organization.shortlist"))
    
    try:
        import pandas as pd
        if file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file)
        elif file.filename.endswith('.csv'):
            df = pd.read_csv(file)
        else:
            flash("Invalid file format. Please upload Excel or CSV.", "danger")
            return redirect(url_for("organization.shortlist"))
        
        # Process rows
        count = 0
        for _, row in df.iterrows():
            usn = str(row.get('USN') or row.get('Roll') or row.get('USN/Roll') or '').strip()
            name = str(row.get('Name') or row.get('Student Name') or '').strip()
            reason = str(row.get('Reason') or row.get('Shortlist Reason') or 'Other').strip()
            
            if usn and name and reason:
                # Check if student exists by USN
                student = Student.query.filter_by(student_id=usn).first()
                
                shortlist = Shortlist(
                    student_id=student.id if student else None,
                    student_usn=usn if not student else None,
                    student_name=name if not student else None,
                    organization_id=org.id,
                    reason=reason,
                    created_by=str(org.id)
                )
                db.session.add(shortlist)
                count += 1
        
        db.session.commit()
        flash(f"Successfully shortlisted {count} students.", "success")
    except Exception as e:
        flash(f"Error processing file: {str(e)}", "danger")
    
    return redirect(url_for("organization.shortlist"))


@organization_bp.route("/shortlist/add", methods=["POST"])
@organization_required
def shortlist_add():
    from flask import request
    student_usn = request.form.get("student_usn", "").strip()
    student_name = request.form.get("student_name", "").strip()
    reason = request.form.get("reason", "").strip()
    org = _current()
    
    if not reason:
        flash("Reason is required.", "danger")
        return redirect(url_for("organization.shortlist"))
    
    # Check if student exists
    student = None
    if student_usn:
        student = Student.query.filter_by(student_id=student_usn).first()
    
    shortlist = Shortlist(
        student_id=student.id if student else None,
        student_usn=student_usn if not student else None,
        student_name=student_name if not student else None,
        organization_id=org.id,
        reason=reason,
        created_by=str(org.id)
    )
    db.session.add(shortlist)
    db.session.commit()
    
    flash("Student added to shortlist.", "success")
    return redirect(url_for("organization.shortlist"))


@organization_bp.route("/shortlist/remove/<int:id>", methods=["POST"])
@organization_required
def shortlist_remove(id):
    from models import Organization
    org = _current()
    item = Shortlist.query.get_or_404(id)
    
    # Only allow removal if it belongs to this organization
    if item.organization_id != org.id:
        flash("You can only remove students from your own shortlist.", "danger")
        return redirect(url_for("organization.shortlist"))
    
    db.session.delete(item)
    db.session.commit()
    flash("Student removed from shortlist.", "success")
    return redirect(url_for("organization.shortlist"))
