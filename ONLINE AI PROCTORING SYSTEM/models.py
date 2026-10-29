# ============================================================
# ONLINE AI PROCTORING SYSTEM - SQLAlchemy models
# ============================================================
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from extensions import db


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
    course = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    semester = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    face_image = db.Column(db.Text, nullable=True)          # base64 face for recognition
    has_face_data = db.Column(db.Boolean, default=False)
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
    course = db.Column(db.String(120), nullable=False)
    department = db.Column(db.String(120), nullable=False)
    semester = db.Column(db.String(20), nullable=False)
    duration_minutes = db.Column(db.Integer, default=30)
    description = db.Column(db.Text, default="")
    status = db.Column(db.String(20), default="active")   # active / inactive
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    questions = db.relationship("Question", backref="exam", lazy=True,
                                cascade="all, delete-orphan")
    attempts = db.relationship("ExamAttempt", backref="exam", lazy=True)

    @property
    def total_questions(self):
        return len(self.questions)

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


# ---------------- Session helpers ----------------
STUDENT_SESSION_KEY = "student_id"
ADMIN_SESSION_KEY = "admin_id"