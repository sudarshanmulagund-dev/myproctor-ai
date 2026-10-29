# ============================================================
# Script to add demo exam results for testing
# Run: python add_demo_results.py
# ============================================================
from datetime import datetime, timedelta
from app import create_app
from models import Exam, ExamAttempt, Student
from extensions import db

def add_demo_results():
    app = create_app()
    with app.app_context():
        # Get students and exams
        cs_student = Student.query.filter_by(student_id="CS-S5-001").first()
        it_student = Student.query.filter_by(student_id="IT-S3-001").first()
        ec_student = Student.query.filter_by(student_id="EC-S6-001").first()
        me_student = Student.query.filter_by(student_id="ME-S4-001").first()
        ce_student = Student.query.filter_by(student_id="CE-S2-001").first()
        cs_s1_student = Student.query.filter_by(student_id="CS-S1-001").first()
        it_s7_student = Student.query.filter_by(student_id="IT-S7-001").first()
        ec_s8_student = Student.query.filter_by(student_id="EC-S8-001").first()

        exam1 = Exam.query.filter_by(title="Computer Science - Midterm").first()
        exam2 = Exam.query.filter_by(title="Algorithms - Quiz").first()

        if not exam1:
            print("Exam 'Computer Science - Midterm' not found. Creating it...")
            exam1 = Exam(
                title="Computer Science - Midterm",
                subject="Data Structures",
                course="B.Tech",
                department="Computer Science",
                semester="Semester 5",
                duration_minutes=15,
                description="Sample CSE midterm examination.",
                status="active"
            )
            db.session.add(exam1)
            db.session.commit()

        if not exam2:
            print("Exam 'Algorithms - Quiz' not found. Creating it...")
            exam2 = Exam(
                title="Algorithms - Quiz",
                subject="Algorithm Analysis",
                course="B.Tech",
                department="Computer Science",
                semester="Semester 5",
                duration_minutes=10,
                description="Short quiz on algorithm analysis.",
                status="active"
            )
            db.session.add(exam2)
            db.session.commit()

        # Clear existing attempts for these students to avoid duplicates
        if cs_student:
            ExamAttempt.query.filter_by(student_id=cs_student.id).delete()
        if it_student:
            ExamAttempt.query.filter_by(student_id=it_student.id).delete()
        if ec_student:
            ExamAttempt.query.filter_by(student_id=ec_student.id).delete()
        if me_student:
            ExamAttempt.query.filter_by(student_id=me_student.id).delete()
        if ce_student:
            ExamAttempt.query.filter_by(student_id=ce_student.id).delete()
        if cs_s1_student:
            ExamAttempt.query.filter_by(student_id=cs_s1_student.id).delete()
        if it_s7_student:
            ExamAttempt.query.filter_by(student_id=it_s7_student.id).delete()
        if ec_s8_student:
            ExamAttempt.query.filter_by(student_id=ec_s8_student.id).delete()

        # Add demo attempts
        attempts = []

        if cs_student and exam1:
            attempts.append(ExamAttempt(
                student_id=cs_student.id,
                exam_id=exam1.id,
                score=8,
                percentage=80.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=5),
                behaviour_status="Good",
                cheating_score=10,
                warnings=1
            ))

        if cs_student and exam2:
            attempts.append(ExamAttempt(
                student_id=cs_student.id,
                exam_id=exam2.id,
                score=9,
                percentage=90.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=3),
                behaviour_status="Good",
                cheating_score=5,
                warnings=0
            ))

        if it_student and exam1:
            attempts.append(ExamAttempt(
                student_id=it_student.id,
                exam_id=exam1.id,
                score=6,
                percentage=60.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=4),
                behaviour_status="Warning",
                cheating_score=30,
                warnings=2
            ))

        if ec_student and exam1:
            attempts.append(ExamAttempt(
                student_id=ec_student.id,
                exam_id=exam1.id,
                score=4,
                percentage=40.0,
                passed=False,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=6),
                behaviour_status="Cancelled",
                cheating_score=85,
                warnings=5
            ))

        if me_student and exam1:
            attempts.append(ExamAttempt(
                student_id=me_student.id,
                exam_id=exam1.id,
                score=7,
                percentage=70.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=2),
                behaviour_status="Good",
                cheating_score=15,
                warnings=1
            ))

        if ce_student and exam1:
            attempts.append(ExamAttempt(
                student_id=ce_student.id,
                exam_id=exam1.id,
                score=5,
                percentage=50.0,
                passed=False,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=1),
                behaviour_status="Warning",
                cheating_score=45,
                warnings=3
            ))

        if cs_s1_student and exam1:
            attempts.append(ExamAttempt(
                student_id=cs_s1_student.id,
                exam_id=exam1.id,
                score=9,
                percentage=90.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=7),
                behaviour_status="Good",
                cheating_score=8,
                warnings=0
            ))

        if it_s7_student and exam2:
            attempts.append(ExamAttempt(
                student_id=it_s7_student.id,
                exam_id=exam2.id,
                score=8,
                percentage=80.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=8),
                behaviour_status="Good",
                cheating_score=12,
                warnings=1
            ))

        if ec_s8_student and exam2:
            attempts.append(ExamAttempt(
                student_id=ec_s8_student.id,
                exam_id=exam2.id,
                score=7,
                percentage=70.0,
                passed=True,
                status="completed",
                started_at=datetime.utcnow() - timedelta(days=10),
                behaviour_status="Good",
                cheating_score=20,
                warnings=1
            ))

        for attempt in attempts:
            db.session.add(attempt)

        db.session.commit()
        print(f"[Demo Results] Added {len(attempts)} exam attempts for demo students.")
        print("[Demo Results] Done! Check the admin results page.")

if __name__ == "__main__":
    add_demo_results()
