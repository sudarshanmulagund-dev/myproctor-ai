# ============================================================
# ONLINE AI PROCTORING SYSTEM - SQLAlchemy models
# ============================================================
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

from extensions import db


class Organization(db.Model):
    __tablename__ = "organization"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    org_type = db.Column(db.String(50), nullable=False)  # 'College', 'Company', 'University'
    code = db.Column(db.String(20), unique=True, nullable=True, index=True)  # Organization access code for students
    email = db.Column(db.String(120), nullable=False, unique=True)
    phone = db.Column(db.String(20), nullable=False)
    website = db.Column(db.String(255), nullable=True)
    location = db.Column(db.String(255), nullable=True)
    hr_contact = db.Column(db.String(120), nullable=True)
    address = db.Column(db.Text, nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    status = db.Column(db.String(20), default="active")  # active / inactive
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    students = db.relationship("Student", backref="organization", lazy=True)
    exams = db.relationship("Exam", backref="organization", lazy=True)

    @property
    def contact_email(self):
        return self.email

    @contact_email.setter
    def contact_email(self, val):
        self.email = val

    @property
    def contact_phone(self):
        return self.phone

    @contact_phone.setter
    def contact_phone(self, val):
        self.phone = val

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def __repr__(self):
        return "<Organization %s (%s)>" % (self.name, self.code or "NO-CODE")


class Admin(db.Model):
    __tablename__ = "admin"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    @staticmethod
    def authenticate(username, pw):
        admin = Admin.query.filter_by(username=username).first()
        if admin and admin.check_password(pw):
            return admin
        return None


class Student(db.Model):
    __tablename__ = "student"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    student_id = db.Column(db.String(30), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone_number = db.Column(db.String(20), nullable=True)
    dob = db.Column(db.String(20), nullable=True)           # Date of birth (YYYY-MM-DD)
    course = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    semester = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    face_image = db.Column(db.Text, nullable=True)          # base64 face for recognition
    has_face_data = db.Column(db.Boolean, default=False)
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    attempts = db.relationship("ExamAttempt", backref="student", lazy=True,
                               cascade="all, delete-orphan")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def __repr__(self):
        return "<Student %s>" % self.student_id


class Exam(db.Model):
    __tablename__ = "exam"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    subject = db.Column(db.String(200), nullable=True, default="")
    course = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    semester = db.Column(db.String(20), nullable=False)
    exam_type = db.Column(db.String(50), nullable=True, default="Internal")  # Internal, Semester, CIE, Assignment, Mock
    duration_minutes = db.Column(db.Integer, default=30)
    description = db.Column(db.Text, default="")
    status = db.Column(db.String(20), default="active")   # active / inactive
    exam_code = db.Column(db.String(20), unique=True, nullable=True, index=True)  # Unique exam access code
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    # ---- Attempt limit & scheduling ----
    max_attempts = db.Column(db.Integer, default=3)          # Max attempts per student (default 3)
    start_date = db.Column(db.DateTime, nullable=True)       # Exam window opens (None = always open)
    end_date = db.Column(db.DateTime, nullable=True)         # Exam window closes (None = never closes)

    questions = db.relationship("Question", backref="exam", lazy=True,
                                cascade="all, delete-orphan")
    attempts = db.relationship("ExamAttempt", backref="exam", lazy=True)

    @property
    def is_open(self):
        """Return True if the current time is within the exam's scheduled window."""
        now = datetime.utcnow()
        if self.start_date and now < self.start_date:
            return False
        if self.end_date and now > self.end_date:
            return False
        return True

    @property
    def total_questions(self):
        return len(self.questions)

    @property
    def total_marks(self):
        return sum(q.marks for q in self.questions)

    def __repr__(self):
        return "<Exam %s>" % self.title


class Question(db.Model):
    __tablename__ = "question"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False, index=True)
    text = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.String(500), nullable=False)
    option_b = db.Column(db.String(500), nullable=False)
    option_c = db.Column(db.String(500), nullable=False)
    option_d = db.Column(db.String(500), nullable=False)
    correct_option = db.Column(db.String(1), nullable=False)   # 'A'|'B'|'C'|'D'
    marks = db.Column(db.Float, default=1.0)


class ExamAttempt(db.Model):
    __tablename__ = "exam_attempt"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False)
    started_at = db.Column(db.DateTime, default=datetime.utcnow)
    submitted_at = db.Column(db.DateTime, nullable=True)
    score = db.Column(db.Float, default=0.0)
    percentage = db.Column(db.Float, default=0.0)
    passed = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20), default="in_progress")  # in_progress/completed/cancelled
    cheating_score = db.Column(db.Float, default=0.0)
    behaviour_status = db.Column(db.String(30), default="Good")  # Good/Warning/Cancelled
    warnings = db.Column(db.Integer, default=0)
    gaze_bad_count = db.Column(db.Integer, default=0)

    answers = db.relationship("Answer", backref="attempt", lazy=True,
                              cascade="all, delete-orphan")
    violations = db.relationship("Violation", backref="attempt", lazy=True,
                                 cascade="all, delete-orphan")


class Answer(db.Model):
    __tablename__ = "answer"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("exam_attempt.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    selected_option = db.Column(db.String(1), nullable=True)


class Violation(db.Model):
    __tablename__ = "violation"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("exam_attempt.id"), nullable=False, index=True)
    violation_type = db.Column(db.String(80), nullable=False)
    message = db.Column(db.Text, nullable=False)
    severity = db.Column(db.String(20), default="warning")   # warning / critical
    weight = db.Column(db.Float, default=1.0)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    screenshot = db.Column(db.Text, nullable=True)  # base64 encoded screenshot captured during violation


class OTP(db.Model):
    __tablename__ = "otp"

    id = db.Column(db.Integer, primary_key=True)
    phone_number = db.Column(db.String(20), nullable=False, index=True)
    otp_code = db.Column(db.String(6), nullable=False)
    user_type = db.Column(db.String(20), nullable=False)  # 'student' or 'admin'
    user_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_used = db.Column(db.Boolean, default=False)

    @staticmethod
    def is_valid(otp_id, otp_code):
        otp = OTP.query.get(otp_id)
        if not otp or otp.is_used:
            return False, None
        if datetime.utcnow() > otp.expires_at:
            return False, None
        if otp.otp_code != otp_code:
            return False, None
        return True, otp

    def mark_used(self):
        self.is_used = True
        db.session.commit()


# ---------------- Session helpers ----------------
STUDENT_SESSION_KEY = "student_id"
ADMIN_SESSION_KEY = "admin_id"
ORGANIZATION_SESSION_KEY = "organization_id"


class Shortlist(db.Model):
    __tablename__ = "shortlist"

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=True)  # Can be null if student not registered yet
    student_usn = db.Column(db.String(50), nullable=True)  # USN/Roll number
    student_name = db.Column(db.String(200), nullable=True)  # Student name
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id"), nullable=True)  # Organization that shortlisted
    reason = db.Column(db.String(200), nullable=False)  # e.g., "Attendance < 60%", "Not registered for exam"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.String(50), nullable=True)  # "admin" or "organization_id"

    student = db.relationship("Student", backref="shortlists")
    organization = db.relationship("Organization", backref="shortlists")

    def __repr__(self):
        return "<Shortlist %s - %s>" % (self.student_usn or self.student.student_id if self.student else "Unknown", self.reason)


def safe_upgrade_schema(app):
    """Safely upgrades database schema for SQLite, MySQL, and PostgreSQL without dropping tables or losing data."""
    with app.app_context():
        from sqlalchemy import inspect, text
        try:
            inspector = inspect(db.engine)
            tables = inspector.get_table_names()

            # 1. Organization table columns
            if "organization" in tables:
                columns = [c["name"] for c in inspector.get_columns("organization")]
                if "code" not in columns:
                    db.session.execute(text("ALTER TABLE organization ADD COLUMN code VARCHAR(20)"))
                    db.session.commit()
                if "website" not in columns:
                    db.session.execute(text("ALTER TABLE organization ADD COLUMN website VARCHAR(255)"))
                    db.session.commit()
                if "location" not in columns:
                    db.session.execute(text("ALTER TABLE organization ADD COLUMN location VARCHAR(255)"))
                    db.session.commit()
                if "hr_contact" not in columns:
                    db.session.execute(text("ALTER TABLE organization ADD COLUMN hr_contact VARCHAR(120)"))
                    db.session.commit()

            # 2. Student table columns
            if "student" in tables:
                columns = [c["name"] for c in inspector.get_columns("student")]
                if "dob" not in columns:
                    db.session.execute(text("ALTER TABLE student ADD COLUMN dob VARCHAR(20)"))
                    db.session.commit()
                if "organization_id" not in columns:
                    db.session.execute(text("ALTER TABLE student ADD COLUMN organization_id INTEGER"))
                    db.session.commit()

            # 3. Exam table columns
            if "exam" in tables:
                columns = [c["name"] for c in inspector.get_columns("exam")]
                if "exam_code" not in columns:
                    db.session.execute(text("ALTER TABLE exam ADD COLUMN exam_code VARCHAR(20)"))
                    db.session.commit()
                if "organization_id" not in columns:
                    db.session.execute(text("ALTER TABLE exam ADD COLUMN organization_id INTEGER"))
                    db.session.commit()
                if "max_attempts" not in columns:
                    db.session.execute(text("ALTER TABLE exam ADD COLUMN max_attempts INTEGER DEFAULT 3"))
                    db.session.commit()

            # 4. Generate org codes for existing organizations lacking one
            orgs = Organization.query.all()
            changed = False
            for org in orgs:
                if not org.code:
                    clean_name = "".join(c for c in org.name if c.isalnum() or c.isspace())
                    words = [w[0].upper() for w in clean_name.split() if w]
                    prefix = ("".join(words)[:3] if words else "ORG").ljust(3, "X")
                    org.code = f"{prefix}-{org.id:03d}"
                    changed = True
            if changed:
                db.session.commit()
        except Exception as exc:
            db.session.rollback()
            print(f"[Schema Upgrade] Notice: {exc}")
