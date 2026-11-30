from datetime import datetime
import pandas as pd
import io

from flask import (Blueprint, flash, redirect, render_template, request, send_file,
                   session, url_for)

from extensions import db
from models import (Answer, Exam, ExamAttempt, Organization, Question, Shortlist, Student, Violation)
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
    from ai.voice import voice_detector
    students = Student.query.count()
    organizations = Organization.query.count()
    exams = Exam.query.count()
    active_exams = Exam.query.filter_by(status="active").count()
    attempts = ExamAttempt.query.count()
    completed_attempts = ExamAttempt.query.filter_by(status="completed").count()
    cancelled_attempts = ExamAttempt.query.filter_by(status="cancelled").count()
    violations = Violation.query.count()
    recent_violations = Violation.query.order_by(Violation.timestamp.desc()).limit(8).all()
    recent_attempts = ExamAttempt.query.order_by(ExamAttempt.started_at.desc()).limit(6).all()

    return render_template("admin/dashboard.html",
                           students=students,
                           organizations=organizations,
                           exams=exams,
                           active_exams=active_exams,
                           attempts=attempts,
                           completed_attempts=completed_attempts,
                           cancelled_attempts=cancelled_attempts,
                           violations=violations,
                           recent_violations=recent_violations,
                           recent_attempts=recent_attempts,
                           audio_available=voice_detector.available)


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


@admin_bp.route("/students/branch/<branch>/semester/<semester>")
@admin_required
def students_semester(branch, semester):
    students = Student.query.filter_by(department=branch, semester=semester).order_by(Student.created_at.desc()).all()
    return render_template("admin/students_semester.html", branch=branch, semester=semester, students=students)



@admin_bp.route("/students/add", methods=["GET", "POST"])
@admin_required
def student_add():
    if request.method == "POST":
        data = request.form
        email = data.get("email", "").strip()
        if not email or Student.query.filter_by(email=email).first():
            flash("A student with that email already exists.", "warning")
            return render_template("admin/student_form.html", student=None)
        
        from routes.auth import _get_branch_code, _get_semester_code, _next_student_seq
        department = data.get("department", "")
        semester = data.get("semester", "")
        
        branch_code = _get_branch_code(department)
        semester_code = _get_semester_code(semester)
        student_id = _next_student_seq(branch_code, semester_code)
        
        s = Student(full_name=data.get("full_name"), student_id=student_id,
                    email=email, phone_number=data.get("phone_number"), course=data.get("course"),
                    department=department, semester=semester)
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
        student.phone_number = data.get("phone_number", student.phone_number)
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
    exams = Exam.query.order_by(Exam.created_at.desc()).all()
    
    # Group exams by branch (department)
    branch_groups = {}
    for e in exams:
        branch = e.department or "General"
        if branch not in branch_groups:
            branch_groups[branch] = []
        branch_groups[branch].append(e)
    
    return render_template("admin/exams.html", branch_groups=branch_groups)


@admin_bp.route("/exams/branch/<branch>")
@admin_required
def exams_branch(branch):
    # Show semester folders for this branch
    all_semesters = sorted([s.semester for s in Student.query.filter_by(department=branch).with_entities(Student.semester).distinct().all() if s.semester])
    return render_template("admin/exams_branch_semester.html", branch=branch, semesters=all_semesters)


@admin_bp.route("/exams/branch/<branch>/<semester>")
@admin_required
def exams_branch_semester(branch, semester):
    exams = Exam.query.filter_by(department=branch, semester=semester).order_by(Exam.created_at.desc()).all()
    return render_template("admin/exams_branch.html", branch=branch, semester=semester, exams=exams)


@admin_bp.route("/exams/create-branch")
@admin_required
def exam_create_branch():
    # Get unique branches from students
    all_branches = sorted([s.department for s in Student.query.with_entities(Student.department).distinct().all() if s.department])
    return render_template("admin/exam_create_branch.html", branches=all_branches)


@admin_bp.route("/exams/create/<branch>", methods=["GET", "POST"])
@admin_required
def exam_create_branch_specific(branch):
    # Show semester folders for this branch
    all_semesters = sorted([s.semester for s in Student.query.filter_by(department=branch).with_entities(Student.semester).distinct().all() if s.semester])
    return render_template("admin/exam_create_semester.html", branch=branch, semesters=all_semesters)


@admin_bp.route("/exams/create/<branch>/<semester>", methods=["GET", "POST"])
@admin_required
def exam_create_semester_specific(branch, semester):
    if request.method == "POST":
        org_id = request.form.get("organization_id")
        exam_code = request.form.get("exam_code", "").strip()
        
        # Auto-generate exam code if not provided
        if not exam_code:
            exam_code = _generate_exam_code()
        
        # Check if exam code already exists
        if Exam.query.filter_by(exam_code=exam_code.upper()).first():
            flash("An exam with this code already exists. Please use a different code.", "danger")
            organizations = Organization.query.filter_by(status="active").all()
            return render_template("admin/exam_form.html", exam=None, organizations=organizations, selected_branch=branch, selected_semester=semester)
        
        e = Exam(title=request.form.get("title"),
                 subject=request.form.get("subject", "").strip(),
                 course=request.form.get("course"),
                 department=request.form.get("department", branch),
                 semester=request.form.get("semester", semester),
                 duration_minutes=int(request.form.get("duration_minutes") or 30),
                 description=request.form.get("description", ""),
                 exam_code=exam_code.upper(),
                 organization_id=int(org_id) if org_id else None,
                 max_attempts=int(request.form.get("max_attempts") or 3),
                 start_date=_parse_dt(request.form.get("start_date")),
                 end_date=_parse_dt(request.form.get("end_date")))
        db.session.add(e)
        db.session.commit()
        flash(f"Exam created with code: {exam_code}. Add questions to it now.", "success")
        return redirect(url_for("admin.exam_questions", exam_id=e.id))
    organizations = Organization.query.filter_by(status="active").all()
    return render_template("admin/exam_form.html", exam=None, organizations=organizations, selected_branch=branch, selected_semester=semester)


def _parse_dt(value):
    """Parse a datetime-local string (YYYY-MM-DDTHH:MM) into a datetime object or None."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except (ValueError, TypeError):
        return None


def _generate_exam_code():
    """Generate a unique 6-character exam code."""
    import random
    import string
    while True:
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        if not Exam.query.filter_by(exam_code=code).first():
            return code


@admin_bp.route("/exams/add", methods=["GET", "POST"])
@admin_required
def exam_add():
    if request.method == "POST":
        org_id = request.form.get("organization_id")
        exam_code = request.form.get("exam_code", "").strip()
        
        # Auto-generate exam code if not provided
        if not exam_code:
            exam_code = _generate_exam_code()
        
        # Check if exam code already exists
        if Exam.query.filter_by(exam_code=exam_code.upper()).first():
            flash("An exam with this code already exists. Please use a different code.", "danger")
            organizations = Organization.query.filter_by(status="active").all()
            return render_template("admin/exam_form.html", exam=None, organizations=organizations)
        
        e = Exam(title=request.form.get("title"),
                 subject=request.form.get("subject", "").strip(),
                 course=request.form.get("course"),
                 department=request.form.get("department"),
                 semester=request.form.get("semester"),
                 exam_type=request.form.get("exam_type", "Internal Assessment"),
                 duration_minutes=int(request.form.get("duration_minutes") or 30),
                 description=request.form.get("description", ""),
                 exam_code=exam_code.upper(),
                 organization_id=int(org_id) if org_id else None,
                 max_attempts=int(request.form.get("max_attempts") or 3),
                 start_date=_parse_dt(request.form.get("start_date")),
                 end_date=_parse_dt(request.form.get("end_date")))
        db.session.add(e)
        db.session.commit()
        flash(f"Exam created with code: {exam_code}. Add questions to it now.", "success")
        return redirect(url_for("admin.exam_questions", exam_id=e.id))
    organizations = Organization.query.filter_by(status="active").all()
    return render_template("admin/exam_form.html", exam=None, organizations=organizations)


@admin_bp.route("/exams/edit/<int:exam_id>", methods=["GET", "POST"])
@admin_required
def exam_edit(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    if request.method == "POST":
        org_id = request.form.get("organization_id")
        exam_code = request.form.get("exam_code", "").strip()
        
        # Check if exam code already exists (excluding current exam)
        if exam_code and exam_code.upper() != exam.exam_code:
            existing = Exam.query.filter_by(exam_code=exam_code.upper()).first()
            if existing:
                flash("An exam with this code already exists. Please use a different code.", "danger")
                organizations = Organization.query.filter_by(status="active").all()
                return render_template("admin/exam_form.html", exam=exam, organizations=organizations)
        
        exam.title = request.form.get("title", exam.title)
        exam.subject = request.form.get("subject", exam.subject).strip()
        exam.course = request.form.get("course", exam.course)
        exam.department = request.form.get("department", exam.department)
        exam.semester = request.form.get("semester", exam.semester)
        exam.duration_minutes = int(request.form.get("duration_minutes") or exam.duration_minutes)
        exam.description = request.form.get("description", exam.description)
        exam.status = request.form.get("status", "active")
        exam.exam_type = request.form.get("exam_type", exam.exam_type or "Internal Assessment")
        exam.exam_code = exam_code.upper() if exam_code else None
        exam.organization_id = int(org_id) if org_id else None
        exam.max_attempts = int(request.form.get("max_attempts") or 3)
        exam.start_date = _parse_dt(request.form.get("start_date"))
        exam.end_date = _parse_dt(request.form.get("end_date"))
        db.session.commit()
        flash("Exam updated.", "success")
        return redirect(url_for("admin.exams"))
    organizations = Organization.query.filter_by(status="active").all()
    return render_template("admin/exam_form.html", exam=exam, organizations=organizations)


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


# ---------------- BULK QUESTION UPLOAD ----------------
@admin_bp.route("/exams/<int:exam_id>/questions/bulk-upload", methods=["GET", "POST"])
@admin_required
def questions_bulk_upload(exam_id):
    exam = Exam.query.get_or_404(exam_id)
    
    if request.method == "POST":
        if 'file' not in request.files:
            flash("No file uploaded.", "danger")
            return redirect(url_for("admin.exam_questions", exam_id=exam_id))
        
        file = request.files['file']
        if file.filename == '':
            flash("No file selected.", "danger")
            return redirect(url_for("admin.exam_questions", exam_id=exam_id))
        
        if not file.filename.endswith(('.xlsx', '.xls')):
            flash("Please upload an Excel file (.xlsx or .xls).", "danger")
            return redirect(url_for("admin.exam_questions", exam_id=exam_id))
        
        try:
            # Read Excel file
            df = pd.read_excel(file)
            
            # Validate required columns
            required_columns = ['question_text', 'option_a', 'option_b', 'option_c', 'option_d', 'correct_answer', 'marks']
            missing_columns = [col for col in required_columns if col not in df.columns]
            
            if missing_columns:
                flash(f"Missing required columns: {', '.join(missing_columns)}", "danger")
                return redirect(url_for("admin.exam_questions", exam_id=exam_id))
            
            # Process questions
            questions_added = 0
            questions_failed = 0
            
            for _, row in df.iterrows():
                try:
                    question = Question(
                        exam_id=exam.id,
                        text=str(row['question_text']).strip(),
                        option_a=str(row['option_a']).strip(),
                        option_b=str(row['option_b']).strip(),
                        option_c=str(row['option_c']).strip(),
                        option_d=str(row['option_d']).strip(),
                        correct_option=str(row['correct_answer']).strip().upper(),
                        marks=float(row['marks']) if pd.notna(row['marks']) else 1.0
                    )
                    
                    # Validate correct option
                    if question.correct_option not in ['A', 'B', 'C', 'D']:
                        questions_failed += 1
                        continue
                    
                    db.session.add(question)
                    questions_added += 1
                    
                except Exception as e:
                    questions_failed += 1
                    continue
            
            db.session.commit()
            
            if questions_added > 0:
                flash(f"Successfully added {questions_added} questions.", "success")
            if questions_failed > 0:
                flash(f"Failed to add {questions_failed} questions (invalid data).", "warning")
            
            return redirect(url_for("admin.exam_questions", exam_id=exam_id))
            
        except Exception as e:
            flash(f"Error processing file: {str(e)}", "danger")
            return redirect(url_for("admin.exam_questions", exam_id=exam_id))
    
    return redirect(url_for("admin.exam_questions", exam_id=exam_id))


@admin_bp.route("/exams/questions/download-template")
@admin_required
def download_question_template():
    """Download Excel template for bulk question upload"""
    # Create template DataFrame
    template_data = {
        'question_text': ['Sample question 1', 'Sample question 2'],
        'option_a': ['Option A for Q1', 'Option A for Q2'],
        'option_b': ['Option B for Q1', 'Option B for Q2'],
        'option_c': ['Option C for Q1', 'Option C for Q2'],
        'option_d': ['Option D for Q1', 'Option D for Q2'],
        'correct_answer': ['A', 'B'],
        'marks': [1, 2]
    }
    
    df = pd.DataFrame(template_data)
    
    # Create Excel file in memory
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Questions')
        
        # Add instructions sheet
        instructions = pd.DataFrame({
            'Column': ['question_text', 'option_a', 'option_b', 'option_c', 'option_d', 'correct_answer', 'marks'],
            'Description': ['The question text', 'First option', 'Second option', 'Third option', 'Fourth option', 'Correct option (A, B, C, or D)', 'Marks for this question (number)'],
            'Example': ['What is 2+2?', '3', '4', '5', '6', 'B', '1']
        })
        instructions.to_excel(writer, index=False, sheet_name='Instructions')
    
    output.seek(0)
    
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='question_upload_template.xlsx'
    )


# ---------------- RESULTS ----------------
@admin_bp.route("/results")
@admin_required
def results():
    students = Student.query.order_by(Student.full_name).all()
    print(f"[Results] Total students: {len(students)}")
    
    # Define branches dynamically based on student records + defaults
    default_branches = ["Computer Science", "Information Technology", "Electronics", "Mechanical", "Civil"]
    db_depts = [s.department for s in students if s.department]
    all_branches = [b for b in default_branches if b in db_depts] + [b for b in sorted(set(db_depts)) if b not in default_branches]
    if not all_branches:
        all_branches = default_branches
    if any(not s.department or s.department == "Other" for s in students):
        if "Other" not in all_branches:
            all_branches.append("Other")
    
    all_semesters = ["Semester 1", "Semester 2", "Semester 3", "Semester 4", "Semester 5", "Semester 6", "Semester 7", "Semester 8", "Unknown"]
    
    # Group students by branch (department) and semester
    branch_semester_groups = {}
    for branch in all_branches:
        branch_semester_groups[branch] = {}
        for semester in all_semesters:
            branch_semester_groups[branch][semester] = []
    
    student_stats_list = []
    
    # Add students to their respective branch/semester with full stats
    for s in students:
        attempts = ExamAttempt.query.filter_by(student_id=s.id).all()
        completed = [a for a in attempts if a.percentage is not None]
        attempt_count = len(attempts)
        avg_percentage = (sum(a.percentage for a in completed) / len(completed)) if completed else 0.0
        highest_percentage = max([a.percentage for a in completed], default=0.0)
        passed_count = sum(1 for a in attempts if a.passed)
        
        info = {
            "student": s,
            "attempt_count": attempt_count,
            "avg_percentage": round(avg_percentage, 1),
            "highest_percentage": round(highest_percentage, 1),
            "passed_count": passed_count,
            "branch": s.department or "Other",
            "semester": s.semester or "Unknown"
        }
        
        student_stats_list.append(info)
        
        branch = s.department or "Other"
        semester = s.semester or "Unknown"
        if branch in branch_semester_groups and semester in branch_semester_groups[branch]:
            branch_semester_groups[branch][semester].append(info)
    
    # Sort students in each branch/semester by score descending and assign semester ranks
    for branch in all_branches:
        for semester in all_semesters:
            branch_semester_groups[branch][semester].sort(
                key=lambda x: (x["avg_percentage"], x["highest_percentage"]),
                reverse=True
            )
            for idx, st in enumerate(branch_semester_groups[branch][semester], start=1):
                st["sem_rank"] = idx
    
    # Filter active students with attempts for toppers leaderboard
    active_students = [s for s in student_stats_list if s["attempt_count"] > 0]
    
    # 1. Overall Toppers (All Branches)
    overall_toppers = sorted(active_students, key=lambda x: (x["avg_percentage"], x["highest_percentage"]), reverse=True)[:10]
    
    # 2. Branch-wise Toppers
    branch_toppers = {}
    for branch in all_branches:
        b_students = [s for s in active_students if s["branch"] == branch]
        if b_students:
            branch_toppers[branch] = sorted(b_students, key=lambda x: (x["avg_percentage"], x["highest_percentage"]), reverse=True)[0]
    
    # 3. Semester-wise Toppers grouped by Branch
    semester_toppers_by_branch = {}
    for branch in all_branches:
        semester_toppers_by_branch[branch] = {}
        for sem in all_semesters:
            s_students = [s for s in active_students if s["branch"] == branch and s["semester"] == sem]
            if s_students:
                semester_toppers_by_branch[branch][sem] = sorted(s_students, key=lambda x: (x["avg_percentage"], x["highest_percentage"]), reverse=True)[0]
            
    return render_template(
        "admin/results.html",
        branch_semester_groups=branch_semester_groups,
        overall_toppers=overall_toppers,
        branch_toppers=branch_toppers,
        semester_toppers_by_branch=semester_toppers_by_branch,
        all_students=student_stats_list,
        all_branches=all_branches,
        all_semesters=all_semesters
    )


@admin_bp.route("/toppers/branch/<branch>")
@admin_required
def toppers_branch(branch):
    students = Student.query.filter_by(department=branch).order_by(Student.full_name).all()
    
    semester_toppers = {}
    
    for s in students:
        attempts = ExamAttempt.query.filter_by(student_id=s.id).all()
        completed = [a for a in attempts if a.percentage is not None]
        if completed:
            avg_percentage = sum(a.percentage for a in completed) / len(completed)
            highest_percentage = max([a.percentage for a in completed])
            
            info = {
                "student": s,
                "avg_percentage": round(avg_percentage, 1),
                "highest_percentage": round(highest_percentage, 1),
                "attempt_count": len(attempts),
                "semester": s.semester or "Unknown"
            }
            
            sem = s.semester or "Unknown"
            if sem not in semester_toppers or info["avg_percentage"] > semester_toppers[sem]["avg_percentage"]:
                semester_toppers[sem] = info
    
    return render_template("admin/toppers_branch.html", branch=branch, semester_toppers=semester_toppers)


@admin_bp.route("/results/branch/<branch>")
@admin_required
def results_branch(branch):
    students = Student.query.filter_by(department=branch).order_by(Student.full_name).all()
    
    semester_groups = {}
    branch_students_info = []
    
    for s in students:
        attempts = ExamAttempt.query.filter_by(student_id=s.id).all()
        completed = [a for a in attempts if a.percentage is not None]
        attempt_count = len(attempts)
        avg_percentage = (sum(a.percentage for a in completed) / len(completed)) if completed else 0.0
        highest_percentage = max([a.percentage for a in completed], default=0.0)
        
        semester = s.semester or "Unknown"
        if semester not in semester_groups:
            semester_groups[semester] = []
        
        info = {
            "student": s,
            "attempt_count": attempt_count,
            "avg_percentage": round(avg_percentage, 1),
            "highest_percentage": round(highest_percentage, 1),
            "semester": semester
        }
        
        semester_groups[semester].append(info)
        branch_students_info.append(info)
    
    # Branch topper
    active_branch_students = [s for s in branch_students_info if s["attempt_count"] > 0]
    branch_topper = sorted(active_branch_students, key=lambda x: (x["avg_percentage"], x["highest_percentage"]), reverse=True)[0] if active_branch_students else None
    
    # Semester toppers within branch
    sem_toppers_in_branch = {}
    for sem, s_list in semester_groups.items():
        act = [s for s in s_list if s["attempt_count"] > 0]
        if act:
            sem_toppers_in_branch[sem] = sorted(act, key=lambda x: (x["avg_percentage"], x["highest_percentage"]), reverse=True)[0]
    
    return render_template(
        "admin/results_branch.html",
        branch=branch,
        semester_groups=semester_groups,
        branch_topper=branch_topper,
        sem_toppers_in_branch=sem_toppers_in_branch
    )


@admin_bp.route("/results/branch/<branch>/semester/<semester>")
@admin_required
def results_semester(branch, semester):
    students = Student.query.filter_by(department=branch, semester=semester).order_by(Student.full_name).all()
    
    student_data = []
    for s in students:
        attempts = ExamAttempt.query.filter_by(student_id=s.id).all()
        completed = [a for a in attempts if a.percentage is not None]
        attempt_count = len(attempts)
        avg_percentage = (sum(a.percentage for a in completed) / len(completed)) if completed else 0.0
        highest_percentage = max([a.percentage for a in completed], default=0.0)
        
        student_data.append({
            "student": s,
            "attempt_count": attempt_count,
            "avg_percentage": round(avg_percentage, 1),
            "highest_percentage": round(highest_percentage, 1)
        })
    
    active_students = [s for s in student_data if s["attempt_count"] > 0]
    semester_topper = sorted(active_students, key=lambda x: (x["avg_percentage"], x["highest_percentage"]), reverse=True)[0] if active_students else None
    
    return render_template(
        "admin/results_semester.html",
        branch=branch,
        semester=semester,
        students=student_data,
        semester_topper=semester_topper
    )


@admin_bp.route("/results/<int:student_id>")
@admin_required
def results_student(student_id):
    student = Student.query.get_or_404(student_id)
    attempts = ExamAttempt.query.filter_by(student_id=student.id).all()
    
    subject_groups = {}
    for a in attempts:
        exam = a.exam
        if not exam:
            continue
        sub = exam.subject or "General"
        if sub not in subject_groups:
            subject_groups[sub] = {
                "subject": sub,
                "attempts": [],
                "passed_count": 0,
                "total_score": 0.0,
            }
        subject_groups[sub]["attempts"].append(a)
        if a.passed:
            subject_groups[sub]["passed_count"] += 1
        subject_groups[sub]["total_score"] += a.percentage

    for sub, data in subject_groups.items():
        count = len(data["attempts"])
        data["avg_percentage"] = data["total_score"] / count if count > 0 else 0.0

    return render_template("admin/results_student.html", student=student, subject_groups=list(subject_groups.values()))


@admin_bp.route("/results/<int:student_id>/subject/<string:subject_name>")
@admin_required
def results_subject(student_id, subject_name):
    student = Student.query.get_or_404(student_id)
    
    if subject_name == "General":
        attempts = (
            ExamAttempt.query
            .join(Exam)
            .filter(ExamAttempt.student_id == student_id)
            .filter((Exam.subject == "") | (Exam.subject == None) | (Exam.subject == "General"))
            .order_by(ExamAttempt.started_at.desc())
            .all()
        )
    else:
        attempts = (
            ExamAttempt.query
            .join(Exam)
            .filter(ExamAttempt.student_id == student_id, Exam.subject == subject_name)
            .order_by(ExamAttempt.started_at.desc())
            .all()
        )
    
    # Prepare data for charts
    chart_data = {
        "labels": [a.exam.title for a in attempts],
        "scores": [a.percentage for a in attempts],
        "passed": sum(1 for a in attempts if a.passed),
        "failed": sum(1 for a in attempts if not a.passed),
        "good_behaviour": sum(1 for a in attempts if a.behaviour_status == "Good"),
        "warning_behaviour": sum(1 for a in attempts if a.behaviour_status == "Warning"),
        "cancelled_behaviour": sum(1 for a in attempts if a.behaviour_status == "Cancelled"),
    }
    
    return render_template("admin/results_subject.html", student=student, subject=subject_name, attempts=attempts, chart_data=chart_data)


# ---------------- SUSPICIOUS LOGS ----------------
@admin_bp.route("/logs")
@admin_required
def logs():
    selected_branch = request.args.get("branch", "").strip()
    selected_semester = request.args.get("semester", "").strip()
    search_query = request.args.get("search", "").strip()

    all_violations = (
        Violation.query
        .order_by(Violation.timestamp.desc())
        .all()
    )

    print(f"[Logs] Total violations: {len(all_violations)}")

    # Defined branches and semesters
    all_branches = ["Computer Science", "Information Technology", "Electronics", "Mechanical", "Civil", "Other"]
    all_semesters = ["Semester 1", "Semester 2", "Semester 3", "Semester 4", "Semester 5", "Semester 6", "Semester 7", "Semester 8", "Unknown"]

    # Group by branch → semester → student
    branch_semester_groups = {}

    for violation in all_violations:
        attempt = violation.attempt
        if not attempt or not attempt.student:
            continue

        student = attempt.student
        branch = student.department or "Other"
        semester = student.semester or "Unknown"

        # Apply server-side filters if requested
        if selected_branch and branch != selected_branch:
            continue
        if selected_semester and semester != selected_semester:
            continue
        if search_query:
            q = search_query.lower()
            if q not in student.student_id.lower() and q not in student.full_name.lower() and q not in violation.message.lower():
                continue

        if branch not in branch_semester_groups:
            branch_semester_groups[branch] = {}

        if semester not in branch_semester_groups[branch]:
            branch_semester_groups[branch][semester] = {}

        if student.id not in branch_semester_groups[branch][semester]:
            branch_semester_groups[branch][semester][student.id] = {
                "student": student,
                "violations": []
            }

        branch_semester_groups[branch][semester][student.id]["violations"].append(violation)

    # Calculate total students per branch
    branch_totals = {}
    for branch, semesters in branch_semester_groups.items():
        total = sum(len(students) for students in semesters.values())
        branch_totals[branch] = total

    return render_template(
        "admin/logs.html",
        branch_semester_groups=branch_semester_groups,
        branch_totals=branch_totals,
        all_branches=all_branches,
        all_semesters=all_semesters,
        selected_branch=selected_branch,
        selected_semester=selected_semester,
        search_query=search_query
    )


@admin_bp.route("/logs/branch/<branch>")
@admin_required
def logs_branch(branch):
    all_violations = (
        Violation.query
        .join(ExamAttempt)
        .join(Student)
        .filter(Student.department == branch)
        .order_by(Violation.timestamp.desc())
        .all()
    )

    # Group by semester → student
    semester_groups = {}

    for violation in all_violations:
        attempt = violation.attempt

        if not attempt or not attempt.student:
            continue

        student = attempt.student
        semester = student.semester or "Unknown"

        if semester not in semester_groups:
            semester_groups[semester] = {}

        if student.id not in semester_groups[semester]:
            semester_groups[semester][student.id] = {
                "student": student,
                "violations": []
            }

        semester_groups[semester][student.id]["violations"].append(violation)

    return render_template(
        "admin/logs_branch.html",
        branch=branch,
        semester_groups=semester_groups
    )


@admin_bp.route("/logs/branch/<branch>/semester/<semester>")
@admin_required
def logs_semester(branch, semester):
    all_violations = (
        Violation.query
        .join(ExamAttempt)
        .join(Student)
        .filter(Student.department == branch, Student.semester == semester)
        .order_by(Violation.timestamp.desc())
        .all()
    )

    # Group by student with attempt info
    student_data = {}

    for violation in all_violations:
        attempt = violation.attempt

        if not attempt or not attempt.student:
            continue

        student = attempt.student

        if student.id not in student_data:
            # Get all attempts for this student
            attempts = ExamAttempt.query.filter_by(student_id=student.id).all()
            total_percentage = sum(a.percentage for a in attempts if a.percentage is not None)
            avg_percentage = total_percentage / len(attempts) if attempts and total_percentage > 0 else 0
            
            student_data[student.id] = {
                "student": student,
                "violations": [],
                "attempts": attempts,
                "avg_percentage": avg_percentage
            }

        student_data[student.id]["violations"].append(violation)

    students_list = list(student_data.values())

    return render_template(
        "admin/logs_semester.html",
        branch=branch,
        semester=semester,
        students=students_list
    )


# ---------------- LOGS: STUDENT EXAMS ----------------
@admin_bp.route("/logs/<int:student_id>")
@admin_required
def logs_student(student_id):
    student = Student.query.get_or_404(student_id)

    attempts = (
        ExamAttempt.query
        .filter_by(student_id=student.id)
        .order_by(ExamAttempt.started_at.desc())
        .all()
    )

    exam_groups = {}

    for attempt in attempts:
        exam = attempt.exam
        if not exam:
            continue

        if exam.id not in exam_groups:
            exam_groups[exam.id] = {
                "exam": exam,
                "attempts": [],
                "violations": [],
                "latest_date": None,
            }

        exam_groups[exam.id]["attempts"].append(attempt)
        exam_groups[exam.id]["violations"].extend(attempt.violations or [])

        if attempt.started_at:
            prev = exam_groups[exam.id]["latest_date"]
            if prev is None or attempt.started_at > prev:
                exam_groups[exam.id]["latest_date"] = attempt.started_at

    return render_template(
        "admin/logs_student.html",
        student=student,
        exam_groups=list(exam_groups.values()),
    )


# ---------------- LOGS: EXAM VIOLATIONS ----------------
@admin_bp.route("/logs/<int:student_id>/exam/<int:exam_id>")
@admin_required
def logs_exam(student_id, exam_id):
    student = Student.query.get_or_404(student_id)
    exam = Exam.query.get_or_404(exam_id)

    attempts = (
        ExamAttempt.query
        .filter_by(student_id=student.id, exam_id=exam.id)
        .order_by(ExamAttempt.started_at.desc())
        .all()
    )

    violations = []
    for attempt in attempts:
        violations.extend(attempt.violations or [])

    violations.sort(key=lambda v: v.timestamp or datetime.min, reverse=True)

    return render_template(
        "admin/logs_exam.html",
        student=student,
        exam=exam,
        attempts=attempts,
        violations=violations,
    )


# ---------------- LOGS: ATTEMPT DETAILS ----------------
@admin_bp.route("/logs/<int:student_id>/exam/<int:exam_id>/attempt/<int:attempt_id>")
@admin_required
def logs_attempt(student_id, exam_id, attempt_id):
    student = Student.query.get_or_404(student_id)
    exam = Exam.query.get_or_404(exam_id)
    attempt = ExamAttempt.query.get_or_404(attempt_id)

    violations = attempt.violations or []
    violations.sort(key=lambda v: v.timestamp or datetime.min, reverse=True)

    return render_template(
        "admin/logs_attempt.html",
        student=student,
        exam=exam,
        attempt=attempt,
        violations=violations,
    )


# ---------------- STUDENT ACTIVITY PAGE ----------------
@admin_bp.route("/student-activity/<int:student_id>")
@admin_required
def student_activity(student_id):
    student = Student.query.get_or_404(student_id)

    attempts = (
        ExamAttempt.query
        .filter_by(student_id=student.id)
        .order_by(ExamAttempt.started_at.desc())
        .all()
    )

    exam_groups = {}

    for attempt in attempts:
        exam = attempt.exam

        if not exam:
            continue

        if exam.id not in exam_groups:
            exam_groups[exam.id] = {
                "exam": exam,
                "attempts": [],
                "violations": []
            }

        exam_groups[exam.id]["attempts"].append(attempt)
        exam_groups[exam.id]["violations"].extend(
            attempt.violations or []
        )

    return render_template(
        "admin/student_activity.html",
        student=student,
        exam_groups=list(exam_groups.values())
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


# ---------------- SHORTLIST MANAGEMENT ----------------
@admin_bp.route("/shortlist")
@admin_required
def shortlist():
    all_shortlists = Shortlist.query.order_by(Shortlist.created_at.desc()).all()
    organizations = Organization.query.filter_by(status="active").all()
    
    # Group shortlists by branch (department)
    branch_groups = {}
    for item in all_shortlists:
        # Get branch from student if exists
        branch = "Other"
        if item.student and item.student.department:
            branch = item.student.department
        
        if branch not in branch_groups:
            branch_groups[branch] = []
        branch_groups[branch].append(item)
    
    return render_template("admin/shortlist.html", shortlists=all_shortlists, organizations=organizations, branch_groups=branch_groups)


@admin_bp.route("/shortlist/branch/<branch>")
@admin_required
def shortlist_branch(branch):
    all_shortlists = Shortlist.query.order_by(Shortlist.created_at.desc()).all()
    
    # Filter shortlists by branch
    branch_items = []
    for item in all_shortlists:
        item_branch = "Other"
        if item.student and item.student.department:
            item_branch = item.student.department
        
        if item_branch == branch:
            branch_items.append(item)
    
    return render_template("admin/shortlist_branch.html", branch=branch, shortlists=branch_items)


@admin_bp.route("/shortlist/branch/<branch>/upload", methods=["POST"])
@admin_required
def shortlist_upload_branch(branch):
    file = request.files.get("file")
    
    if not file:
        flash("Please select a file to upload.", "danger")
        return redirect(url_for("admin.shortlist_branch", branch=branch))
    
    try:
        if file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file)
        elif file.filename.endswith('.csv'):
            df = pd.read_csv(file)
        else:
            flash("Invalid file format. Please upload Excel or CSV.", "danger")
            return redirect(url_for("admin.shortlist_branch", branch=branch))
        
        # Parse and validate data for preview
        preview_data = []
        for _, row in df.iterrows():
            usn = str(row.get('USN') or row.get('Roll') or row.get('USN/Roll') or '').strip()
            name = str(row.get('Name') or row.get('Student Name') or '').strip()
            reason = str(row.get('Reason') or row.get('Shortlist Reason') or 'Other').strip()
            
            # Allow either USN or Name (at least one required)
            if not usn and not name:
                continue
            
            # If reason is empty, use default
            if not reason:
                reason = 'Other'
            
            # Check if student exists (by USN or by Name)
            student = None
            if usn:
                student = Student.query.filter_by(student_id=usn).first()
            elif name:
                student = Student.query.filter(Student.full_name.ilike(f'%{name}%')).first()
            
            # Only include if student belongs to this branch
            if student and student.department == branch:
                preview_data.append({
                    'usn': student.student_id,
                    'name': student.full_name,
                    'reason': reason,
                    'student_exists': True,
                    'student_name': student.full_name
                })
            else:
                preview_data.append({
                    'usn': usn,
                    'name': name,
                    'reason': reason,
                    'student_exists': False,
                    'student_name': 'Not found or wrong branch'
                })
        
        if not preview_data:
            flash("No valid data found in file or no students from this branch.", "warning")
            return redirect(url_for("admin.shortlist_branch", branch=branch))
        
        # Store preview data in session
        session['shortlist_preview'] = preview_data
        session['shortlist_branch'] = branch
        
        return render_template("admin/shortlist_preview.html", branch=branch, preview_data=preview_data)
        
    except Exception as e:
        flash(f"Error processing file: {str(e)}", "danger")
        return redirect(url_for("admin.shortlist_branch", branch=branch))


@admin_bp.route("/shortlist/confirm-upload", methods=["POST"])
@admin_required
def shortlist_confirm_upload():
    preview_data = session.get('shortlist_preview', [])
    branch = session.get('shortlist_branch', '')
    from_main = session.get('shortlist_from_main', False)
    
    if not preview_data:
        flash("No preview data found. Please upload file again.", "danger")
        return redirect(url_for("admin.shortlist"))
    
    try:
        count = 0
        for item in preview_data:
            if item['student_exists']:
                student = Student.query.filter_by(student_id=item['usn']).first()
                if student:
                    # Check if already shortlisted
                    existing = Shortlist.query.filter_by(student_id=student.id).first()
                    if not existing:
                        shortlist = Shortlist(
                            student_id=student.id,
                            reason=item['reason'],
                            created_by="admin"
                        )
                        db.session.add(shortlist)
                        count += 1
        
        db.session.commit()
        
        # Clear session data
        session.pop('shortlist_preview', None)
        session.pop('shortlist_branch', None)
        session.pop('shortlist_from_main', None)
        
        flash(f"Successfully shortlisted {count} students.", "success")
        
        # Redirect based on where upload came from
        if from_main:
            return redirect(url_for("admin.shortlist"))
        else:
            return redirect(url_for("admin.shortlist_branch", branch=branch))
        
    except Exception as e:
        flash(f"Error saving shortlist: {str(e)}", "danger")
        if from_main:
            return redirect(url_for("admin.shortlist"))
        else:
            return redirect(url_for("admin.shortlist_branch", branch=branch))


@admin_bp.route("/shortlist/download-template")
@admin_required
def download_shortlist_template():
    """Download Excel template for shortlist upload"""
    # Define shortlist reasons
    reasons = [
        "Attendance < 60%",
        "Not registered for exam",
        "Fee not paid",
        "Disciplinary action",
        "Other"
    ]
    
    # Create template DataFrame with sample data
    template_data = {
        'USN': ['1MS20CS001', '1MS20CS002', '1MS20CS003'],
        'Name': ['John Doe', 'Jane Smith', 'Bob Johnson'],
        'Reason': ['Attendance < 60%', 'Fee not paid', 'Not registered for exam']
    }
    
    df = pd.DataFrame(template_data)
    
    # Create Excel file in memory
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Shortlist')
        
        # Add instructions sheet
        instructions = pd.DataFrame({
            'Column': ['USN', 'Name', 'Reason'],
            'Description': ['Student USN / Roll Number', 'Student Name', 'Reason for shortlisting'],
            'Example': ['1MS20CS001', 'John Doe', 'Attendance < 60%'],
            'Valid Values': ['Existing student USN', 'Full name', 'Attendance < 60%, Not registered for exam, Fee not paid, Disciplinary action, Other']
        })
        instructions.to_excel(writer, index=False, sheet_name='Instructions')
        
        # Add reasons sheet for reference
        reasons_df = pd.DataFrame({
            'Reason': reasons,
            'Description': [
                'Student has less than 60% attendance',
                'Student has not registered for the exam',
                'Student has not paid the required fees',
                'Student has disciplinary issues',
                'Other reasons not listed above'
            ]
        })
        reasons_df.to_excel(writer, index=False, sheet_name='Reasons')
    
    output.seek(0)
    
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='shortlist_upload_template.xlsx'
    )


@admin_bp.route("/shortlist/upload", methods=["POST"])
@admin_required
def shortlist_upload():
    file = request.files.get("file")
    branch = request.form.get("branch", "").strip()
    organization_id = request.form.get("organization_id")
    
    if not file:
        flash("Please select a file to upload.", "danger")
        return redirect(url_for("admin.shortlist"))
    
    try:
        if file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file)
        elif file.filename.endswith('.csv'):
            df = pd.read_csv(file)
        else:
            flash("Invalid file format. Please upload Excel or CSV.", "danger")
            return redirect(url_for("admin.shortlist"))
        
        # Parse and validate data for preview
        preview_data = []
        for _, row in df.iterrows():
            usn = str(row.get('USN') or row.get('Roll') or row.get('USN/Roll') or '').strip()
            name = str(row.get('Name') or row.get('Student Name') or '').strip()
            reason = str(row.get('Reason') or row.get('Shortlist Reason') or 'Other').strip()
            
            # Allow either USN or Name (at least one required)
            if not usn and not name:
                continue
            
            # If reason is empty, use default
            if not reason:
                reason = 'Other'
            
            # Check if student exists (by USN or by Name)
            student = None
            if usn:
                student = Student.query.filter_by(student_id=usn).first()
            elif name:
                student = Student.query.filter(Student.full_name.ilike(f'%{name}%')).first()
            
            # Filter by branch if specified
            if branch and student and student.department != branch:
                continue
            
            if student:
                preview_data.append({
                    'usn': student.student_id,
                    'name': student.full_name,
                    'reason': reason,
                    'student_exists': True,
                    'student_name': student.full_name
                })
            else:
                preview_data.append({
                    'usn': usn,
                    'name': name,
                    'reason': reason,
                    'student_exists': False,
                    'student_name': 'Not found'
                })
        
        if not preview_data:
            flash("No valid data found in file or no students match the branch filter.", "warning")
            return redirect(url_for("admin.shortlist"))
        
        # Store preview data in session
        session['shortlist_preview'] = preview_data
        session['shortlist_branch'] = branch or 'All'
        session['shortlist_from_main'] = True
        
        # Group preview data by branch and semester
        branch_semester_groups = {}
        for item in preview_data:
            if item['student_exists']:
                student = Student.query.filter_by(student_id=item['usn']).first()
                if student:
                    item_branch = student.department or 'Other'
                    item_semester = student.semester or 'Unknown'
                    
                    if item_branch not in branch_semester_groups:
                        branch_semester_groups[item_branch] = {}
                    if item_semester not in branch_semester_groups[item_branch]:
                        branch_semester_groups[item_branch][item_semester] = []
                    
                    branch_semester_groups[item_branch][item_semester].append(item)
        
        return render_template("admin/shortlist_preview.html", branch=branch or 'All', preview_data=preview_data, branch_semester_groups=branch_semester_groups)
        
    except Exception as e:
        flash(f"Error processing file: {str(e)}", "danger")
        return redirect(url_for("admin.shortlist"))


@admin_bp.route("/shortlist/add", methods=["POST"])
@admin_required
def shortlist_add():
    branch = request.form.get("branch", "").strip()
    student_usn = request.form.get("student_usn", "").strip()
    student_name = request.form.get("student_name", "").strip()
    reason = request.form.get("reason", "").strip()
    
    if not reason:
        flash("Reason is required.", "danger")
        return redirect(url_for("admin.shortlist"))
    
    # Check if student exists
    student = None
    if student_usn:
        student = Student.query.filter_by(student_id=student_usn).first()
    
    # If branch is specified and student exists, verify student belongs to that branch
    if branch and student and student.department != branch:
        flash(f"Student does not belong to {branch} branch.", "danger")
        return redirect(url_for("admin.shortlist"))
    
    # Check if student is already shortlisted
    if student:
        existing = Shortlist.query.filter_by(student_id=student.id).first()
        if existing:
            flash("Student has already been added to shortlist.", "warning")
            return redirect(url_for("admin.shortlist"))
    else:
        existing = Shortlist.query.filter_by(student_usn=student_usn).first()
        if existing:
            flash("Student has already been added to shortlist.", "warning")
            return redirect(url_for("admin.shortlist"))
    
    shortlist = Shortlist(
        student_id=student.id if student else None,
        student_usn=student_usn if not student else None,
        student_name=student_name if not student else None,
        reason=reason,
        created_by="admin"
    )
    db.session.add(shortlist)
    db.session.commit()
    
    flash("Student added to shortlist.", "success")
    return redirect(url_for("admin.shortlist"))


@admin_bp.route("/shortlist/remove/<int:id>", methods=["POST"])
@admin_required
def shortlist_remove(id):
    item = Shortlist.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    flash("Student removed from shortlist.", "success")
    return redirect(url_for("admin.shortlist"))


# ---------------- ORGANIZATION MANAGEMENT ----------------
def _generate_org_code(org_name):
    import random, string
    clean_name = "".join(c for c in org_name if c.isalnum() or c.isspace())
    words = [w[0].upper() for w in clean_name.split() if w]
    prefix = ("".join(words)[:3] if words else "ORG").ljust(3, "X")
    while True:
        code = f"{prefix}-{random.randint(100, 999)}"
        if not Organization.query.filter_by(code=code).first():
            return code


@admin_bp.route("/organizations")
@admin_required
def organizations():
    all_orgs = Organization.query.order_by(Organization.created_at.desc()).all()
    org_data = []
    for org in all_orgs:
        exams_count = Exam.query.filter_by(organization_id=org.id).count()
        students_count = Student.query.filter_by(organization_id=org.id).count()
        attempts_count = ExamAttempt.query.join(Exam).filter(Exam.organization_id == org.id).count()
        completed_count = ExamAttempt.query.join(Exam).filter(Exam.organization_id == org.id, ExamAttempt.status == "completed").count()
        violations_count = Violation.query.join(ExamAttempt).join(Exam).filter(Exam.organization_id == org.id).count()
        org_data.append({
            "org": org,
            "exams_count": exams_count,
            "students_count": students_count,
            "attempts_count": attempts_count,
            "completed_count": completed_count,
            "violations_count": violations_count,
        })
    return render_template("admin/organizations.html", organizations=all_orgs, org_data=org_data)


@admin_bp.route("/organizations/add", methods=["GET", "POST"])
@admin_required
def organization_add():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        org_type = request.form.get("org_type", "College").strip()
        code = request.form.get("code", "").strip().upper()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        website = request.form.get("website", "").strip()
        location = request.form.get("location", "").strip()
        hr_contact = request.form.get("hr_contact", "").strip()
        address = request.form.get("address", "").strip()
        password = request.form.get("password", "").strip() or "org123"

        if not name or not email:
            flash("Organization name and email are required.", "danger")
            return render_template("admin/organization_form.html", org=None)

        if Organization.query.filter_by(email=email).first():
            flash("An organization with this email already exists.", "danger")
            return render_template("admin/organization_form.html", org=None)

        if not code:
            code = _generate_org_code(name)
        elif Organization.query.filter_by(code=code).first():
            flash("An organization with this code already exists. Please choose another code.", "danger")
            return render_template("admin/organization_form.html", org=None)

        org = Organization(
            name=name,
            org_type=org_type,
            code=code,
            email=email,
            phone=phone or "0000000000",
            website=website,
            location=location,
            hr_contact=hr_contact,
            address=address,
            status="active"
        )
        org.set_password(password)
        db.session.add(org)
        db.session.commit()
        flash(f"Organization '{name}' added successfully with code: {code}. Default password: {password}", "success")
        return redirect(url_for("admin.organizations"))

    return render_template("admin/organization_form.html", org=None)


@admin_bp.route("/organizations/edit/<int:org_id>", methods=["GET", "POST"])
@admin_required
def organization_edit(org_id):
    org = Organization.query.get_or_404(org_id)
    if request.method == "POST":
        name = request.form.get("name", org.name).strip()
        code = request.form.get("code", org.code or "").strip().upper()
        email = request.form.get("email", org.email).strip()
        password = request.form.get("password", "").strip()

        # Check unique email excluding current org
        existing_email = Organization.query.filter_by(email=email).first()
        if existing_email and existing_email.id != org.id:
            flash("Another organization is already registered with this email.", "danger")
            return render_template("admin/organization_form.html", org=org)

        # Check unique code excluding current org
        if code:
            existing_code = Organization.query.filter_by(code=code).first()
            if existing_code and existing_code.id != org.id:
                flash("Another organization is already using this code.", "danger")
                return render_template("admin/organization_form.html", org=org)

        org.name = name
        org.org_type = request.form.get("org_type", org.org_type)
        org.code = code or org.code
        org.email = email
        org.phone = request.form.get("phone", org.phone).strip()
        org.website = request.form.get("website", org.website).strip()
        org.location = request.form.get("location", org.location).strip()
        org.hr_contact = request.form.get("hr_contact", org.hr_contact).strip()
        org.address = request.form.get("address", org.address).strip()
        org.status = request.form.get("status", org.status)
        if password:
            org.set_password(password)
        db.session.commit()
        flash(f"Organization '{org.name}' updated successfully.", "success")
        return redirect(url_for("admin.organizations"))

    return render_template("admin/organization_form.html", org=org)


@admin_bp.route("/organizations/toggle-status/<int:org_id>", methods=["POST"])
@admin_required
def organization_toggle_status(org_id):
    org = Organization.query.get_or_404(org_id)
    org.status = "inactive" if org.status == "active" else "active"
    db.session.commit()
    flash(f"Organization '{org.name}' is now {org.status}.", "info")
    return redirect(url_for("admin.organizations"))


@admin_bp.route("/organizations/delete/<int:org_id>", methods=["POST"])
@admin_required
def organization_delete(org_id):
    org = Organization.query.get_or_404(org_id)
    exam_count = Exam.query.filter_by(organization_id=org.id).count()
    student_count = Student.query.filter_by(organization_id=org.id).count()
    if exam_count > 0 or student_count > 0:
        flash(f"Cannot delete '{org.name}'. It has {exam_count} associated exams and {student_count} registered students. Deactivate it instead.", "danger")
        return redirect(url_for("admin.organizations"))

    db.session.delete(org)
    db.session.commit()
    flash("Organization deleted successfully.", "success")
    return redirect(url_for("admin.organizations"))
    return redirect(url_for("admin.organizations"))