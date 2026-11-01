import os
import random
import time
from datetime import datetime, timedelta

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from ai.sms_service import sms_service
from extensions import db
from models import ADMIN_SESSION_KEY, OTP, STUDENT_SESSION_KEY, ORGANIZATION_SESSION_KEY, Admin, Student, Organization

auth_bp = Blueprint("auth", __name__)


def _get_branch_code(department):
    """Convert department name to branch code."""
    dept_lower = department.lower()
    if "computer" in dept_lower or "cse" in dept_lower:
        return "CS"
    elif "information" in dept_lower or "it" in dept_lower:
        return "IT"
    elif "electronics" in dept_lower or "ec" in dept_lower:
        return "EC"
    elif "mechanical" in dept_lower or "me" in dept_lower:
        return "ME"
    elif "civil" in dept_lower or "ce" in dept_lower:
        return "CE"
    else:
        return "OT"  # Other


def _get_semester_code(semester):
    """Convert semester to code (e.g., 'Semester 5' -> 'S5')."""
    sem_lower = semester.lower()
    if "sem" in sem_lower:
        # Extract number from "Semester 5" or "Sem 5"
        import re
        match = re.search(r'\d+', sem_lower)
        if match:
            return "S" + match.group()
    return "S1"  # Default


def _next_student_seq(branch_code, semester_code):
    """Generate student ID based on branch and semester."""
    prefix = f"{branch_code}-{semester_code}-"
    
    # Find the highest sequence number for this branch/semester
    import re
    max_seq = 0
    students = Student.query.filter(Student.student_id.like(f"{prefix}%")).all()
    for student in students:
        match = re.search(rf'{prefix}(\d+)', student.student_id)
        if match:
            seq = int(match.group(1))
            if seq > max_seq:
                max_seq = seq
    
    next_seq = max_seq + 1
    return f"{prefix}{next_seq:03d}"


# ---------------- HOME / ABOUT ----------------
@auth_bp.route("/")
def home():
    return render_template("index.html")


@auth_bp.route("/about")
def about():
    return render_template("about.html")


# ---------------- ORGANIZATION REGISTRATION ----------------
@auth_bp.route("/register-organization", methods=["GET", "POST"])
def register_organization():
    if request.method == "POST":
        data = request.form
        name = data.get("name", "").strip()
        org_type = data.get("org_type", "").strip()
        email = data.get("email", "").strip()
        phone = data.get("phone", "").strip()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")
        address = data.get("address", "").strip()

        if not (name and org_type and email and phone and password):
            flash("All required fields must be filled.", "danger")
            return redirect(url_for("auth.register_organization"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.register_organization"))

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for("auth.register_organization"))

        # Check if email already exists
        if Organization.query.filter_by(email=email).first():
            flash("An organization with this email already exists.", "warning")
            return redirect(url_for("auth.register_organization"))

        # Create organization
        org = Organization(
            name=name,
            org_type=org_type,
            email=email,
            phone=phone,
            address=address
        )
        org.set_password(password)

        db.session.add(org)
        db.session.commit()

        flash("Organization registered successfully! You can now login to manage exams.", "success")
        return redirect(url_for("auth.organization_login"))

    return render_template("register_org.html")


# ---------------- ORGANIZATION LOGIN ----------------
@auth_bp.route("/organization-login", methods=["GET", "POST"])
def organization_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        org = Organization.query.filter_by(email=email).first()
        if not org or not org.check_password(password):
            flash("Invalid email or password.", "danger")
            return redirect(url_for("auth.organization_login"))

        if org.status != "active":
            flash("Your organization account is not active.", "danger")
            return redirect(url_for("auth.organization_login"))

        session[ORGANIZATION_SESSION_KEY] = org.id
        return redirect(url_for("organization.dashboard"))

    return render_template("organization_login.html")


@auth_bp.route("/organization-logout")
def organization_logout():
    session.pop(ORGANIZATION_SESSION_KEY, None)
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.organization_login"))


# ---------------- COMPANY REGISTRATION (alias for organization) ----------------
@auth_bp.route("/company-register", methods=["GET", "POST"])
def company_register():
    if request.method == "POST":
        data = request.form
        name = data.get("name", "").strip()
        email = data.get("email", "").strip()
        phone = data.get("phone", "").strip()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")
        address = data.get("address", "").strip()

        if not (name and email and phone and password):
            flash("All required fields must be filled.", "danger")
            return redirect(url_for("auth.company_register"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.company_register"))

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for("auth.company_register"))

        # Check if email already exists
        if Organization.query.filter_by(email=email).first():
            flash("A company with this email already exists.", "warning")
            return redirect(url_for("auth.company_register"))

        # Create organization with type "Company"
        org = Organization(
            name=name,
            org_type="Company",
            email=email,
            phone=phone,
            address=address
        )
        org.set_password(password)

        db.session.add(org)
        db.session.commit()

        flash("Company registered successfully! You can now login to manage exams.", "success")
        return redirect(url_for("auth.company_login"))

    return render_template("company/register.html")


# ---------------- COMPANY LOGIN (alias for organization) ----------------
@auth_bp.route("/company-login", methods=["GET", "POST"])
def company_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        org = Organization.query.filter_by(email=email, org_type="Company").first()
        if not org or not org.check_password(password):
            flash("Invalid email or password.", "danger")
            return redirect(url_for("auth.company_login"))

        if org.status != "active":
            flash("Your company account is not active.", "danger")
            return redirect(url_for("auth.company_login"))

        session[ORGANIZATION_SESSION_KEY] = org.id
        return redirect(url_for("organization.dashboard"))

    return render_template("company/login.html")


# ---------------- COMPANY LOGOUT ----------------
@auth_bp.route("/company-logout")
def company_logout():
    session.pop(ORGANIZATION_SESSION_KEY, None)
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.company_login"))


# ---------------- ORGANIZATION FORGOT PASSWORD ----------------
@auth_bp.route("/organization-forgot-password", methods=["GET", "POST"])
def organization_forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        org = Organization.query.filter_by(email=email).first()
        
        if not org:
            flash("No organization found with this email.", "danger")
            return redirect(url_for("auth.organization_forgot_password"))
        
        # Generate OTP
        import random
        otp_code = str(random.randint(100000, 999999))
        expires_at = datetime.utcnow() + timedelta(minutes=10)
        
        # Create OTP record
        otp = OTP(
            phone_number=email,  # Using email as phone_number for organizations
            otp_code=otp_code,
            user_type="organization",
            user_id=org.id,
            expires_at=expires_at
        )
        db.session.add(otp)
        db.session.commit()
        
        # Send OTP via email
        try:
            from flask_mail import Message
            from flask import current_app
            
            msg = Message(
                subject="Password Reset OTP - AI Proctoring System",
                recipients=[email],
                body=f"""
Your OTP for password reset is: {otp_code}

This OTP will expire in 10 minutes.

If you did not request this, please ignore this email.

- AI Proctoring System
                """.strip()
            )
            
            # Try to send email
            if current_app.config.get("MAIL_USERNAME") and current_app.config.get("MAIL_PASSWORD"):
                current_app.mail.send(msg)
                flash("OTP has been sent to your email. Please check your inbox.", "success")
            else:
                # Fallback to demo mode if email not configured
                flash(f"Email not configured. OTP for demo: {otp_code}", "warning")
            
            return redirect(url_for("auth.organization_verify_otp", email=email))
        except Exception as e:
            flash(f"Error sending OTP: {str(e)}", "danger")
            return redirect(url_for("auth.organization_forgot_password"))
    
    return render_template("organization_forgot_password.html")


@auth_bp.route("/organization-verify-otp", methods=["GET", "POST"])
def organization_verify_otp():
    email = request.args.get("email", "")
    
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        otp_code = request.form.get("otp", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")
        
        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.organization_verify_otp", email=email))
        
        if len(new_password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for("auth.organization_verify_otp", email=email))
        
        # Find valid OTP
        otp = OTP.query.filter_by(phone_number=email, otp_code=otp_code, user_type="organization")\
            .order_by(OTP.created_at.desc()).first()
        
        if not otp or not otp.is_valid(otp.id, otp_code)[0]:
            flash("Invalid or expired OTP.", "danger")
            return redirect(url_for("auth.organization_verify_otp", email=email))
        
        # Get organization
        org = Organization.query.get(otp.user_id)
        if not org:
            flash("Organization not found.", "danger")
            return redirect(url_for("auth.organization_forgot_password"))
        
        # Update password
        org.set_password(new_password)
        otp.mark_used()
        db.session.commit()
        
        flash("Password reset successfully. Please login with your new password.", "success")
        return redirect(url_for("auth.organization_login"))
    
    return render_template("organization_verify_otp.html", email=email)


# ---------------- STUDENT REGISTRATION ----------------
@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.form
        full_name = data.get("full_name", "").strip()
        email = data.get("email", "").strip()
        phone_number = data.get("phone_number", "").strip()
        dob = data.get("dob", "").strip()
        org_code = data.get("org_code", "").strip()
        course = data.get("course", "").strip()
        department = data.get("department", "").strip()
        semester = data.get("semester", "").strip()
        password = data.get("password", "")

        if not (full_name and email and course and department and semester and password):
            flash("All required fields must be filled.", "danger")
            return redirect(url_for("auth.register"))

        if Student.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "warning")
            return redirect(url_for("auth.register"))

        # Validate organization code if provided
        organization_id = None
        if org_code:
            org = Organization.query.filter_by(code=org_code.upper()).first()
            if not org:
                flash("Invalid organization code. Please check and try again.", "danger")
                return redirect(url_for("auth.register"))
            if org.status != "active":
                flash("This organization is not currently active.", "danger")
                return redirect(url_for("auth.register"))
            organization_id = org.id

        # Generate student ID based on branch and semester
        branch_code = _get_branch_code(department)
        semester_code = _get_semester_code(semester)
        student_id = _next_student_seq(branch_code, semester_code)
        
        student = Student(
            full_name=full_name,
            student_id=student_id,
            email=email,
            phone_number=phone_number,
            dob=dob,
            organization_id=organization_id,
            course=course,
            department=department,
            semester=semester
        )
        student.set_password(password)
        db.session.add(student)
        db.session.commit()
        

        # Show registration success page with student ID displayed for 5s
        return redirect(url_for("auth.register_success", student_id=student.student_id))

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
        exam_code = request.form.get("exam_code", "").strip()

        student = Student.query.filter_by(student_id=sid).first()
        if not student or not student.check_password(password):
            flash("Invalid Student ID or Password.", "danger")
            return redirect(url_for("auth.student_login"))

        # Store exam code in session if provided
        if exam_code:
            session["exam_code"] = exam_code.upper()
        else:
            session.pop("exam_code", None)

        # If the student has face data, require face verification before login
        if student.has_face_data:
            return render_template("student_login.html", need_face=True, student=student)

        # Otherwise authenticate directly
        session[STUDENT_SESSION_KEY] = student.id
        return redirect(url_for("student.dashboard"))

    return render_template("student_login.html")


@auth_bp.route("/student-login/complete", methods=["POST"])
def student_login_complete():
    """Complete login only after successful face verification."""

    data = request.get_json(silent=True) or {}
    student_id = (data.get("student_id") or "").strip()

    student = Student.query.filter_by(student_id=student_id).first()

    if not student:
        return {
            "ok": False,
            "error": "Student not found."
        }, 404

    # Check that this student's face was verified
    verified_student_id = session.get("face_verified_student")

    if verified_student_id != student.id:
        return {
            "ok": False,
            "error": "Face verification is required before login."
        }, 403

    # Face verification succeeded
    session[STUDENT_SESSION_KEY] = student.id

    # Remove temporary verification flag
    session.pop("face_verified_student", None)

    return {
        "ok": True,
        "redirect": "/student/dashboard"
    }


# ---------------- REGISTER SUCCESS PAGE ----------------
@auth_bp.route("/register-success/<student_id>")
def register_success(student_id):
    student = Student.query.filter_by(student_id=student_id).first()
    if not student:
        flash("Student record not found.", "danger")
        return redirect(url_for("auth.register"))
    return render_template("register_success.html", student_id=student_id)


# ---------------- FORGOT PASSWORD ----------------
@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        student = Student.query.filter_by(email=email).first()
        if not student:
            flash("No account found with this email address.", "danger")
            return redirect(url_for("auth.forgot_password"))
        
        if not student.phone_number:
            flash("No phone number registered for this account. Please contact admin.", "danger")
            return redirect(url_for("auth.forgot_password"))
        
        # Generate 6-digit OTP
        otp_code = sms_service.generate_otp()
        
        # Create OTP record
        otp = OTP(
            phone_number=student.phone_number,
            otp_code=otp_code,
            user_type="student",
            user_id=student.id,
            expires_at=datetime.utcnow() + timedelta(minutes=10)
        )
        db.session.add(otp)
        db.session.commit()
        
        # Send OTP via SMS
        success, message, demo_otp = sms_service.send_otp(
            student.phone_number, 
            otp_code, 
            user_type="student"
        )
        
        if success:
            session["reset_otp_id"] = otp.id
            session["reset_email"] = email
            flash(message, "success")
            return redirect(url_for("auth.verify_otp"))
        else:
            flash(f"Failed to send OTP: {message}", "danger")
            return redirect(url_for("auth.forgot_password"))
        
    return render_template("forgot_password.html")


# ---------------- VERIFY OTP ----------------
@auth_bp.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    email = session.get("reset_email")
    otp_id = session.get("reset_otp_id")
    
    if not email or not otp_id:
        flash("Please enter your registered email first.", "warning")
        return redirect(url_for("auth.forgot_password"))

    student = Student.query.filter_by(email=email).first()
    
    if request.method == "POST":
        # Handle OTP digits concatenation
        otp_digits = [
            request.form.get("d0", ""),
            request.form.get("d1", ""),
            request.form.get("d2", ""),
            request.form.get("d3", ""),
            request.form.get("d4", ""),
            request.form.get("d5", "")
        ]
        entered_otp = "".join(otp_digits).strip()
        
        # Validate OTP using model
        is_valid, otp_record = OTP.is_valid(otp_id, entered_otp)
        
        if not is_valid:
            flash("Invalid or expired verification code. Please try again.", "danger")
            return render_template("verify_otp.html", email=email, student=student)
        
        # Mark OTP as used
        otp_record.mark_used()
        
        session["otp_verified_email"] = email
        session["otp_verified_user_id"] = student.id
        session.pop("reset_otp_id", None)
        flash("Identity verified successfully. Please set your new password.", "success")
        return redirect(url_for("auth.reset_password"))
            
    return render_template("verify_otp.html", email=email, student=student)


# ---------------- RESET PASSWORD ----------------
@auth_bp.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    email = session.get("otp_verified_email")
    if not email:
        flash("Unauthorized. Please request a new OTP first.", "danger")
        return redirect(url_for("auth.forgot_password"))
        
    if request.method == "POST":
        new_password = request.form.get("password")
        confirm_password = request.form.get("confirm_password")
        
        if not new_password or len(new_password) < 5:
            flash("Password must be at least 5 characters long.", "danger")
            return redirect(url_for("auth.reset_password"))
            
        if new_password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("auth.reset_password"))
            
        student = Student.query.filter_by(email=email).first()
        if student:
            student.set_password(new_password)
            db.session.commit()
            session.pop("otp_verified_email", None)
            session.pop("reset_email", None)
            flash("Your password has been successfully reset. You can now log in.", "success")
            return redirect(url_for("auth.student_login"))
        else:
            flash("Student not found.", "danger")
            return redirect(url_for("auth.forgot_password"))
            
    return render_template("reset_password.html")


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