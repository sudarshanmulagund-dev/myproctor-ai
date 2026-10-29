from app import app
from extensions import db
from models import Violation, ExamAttempt, Student, Exam
from datetime import datetime, timedelta

with app.app_context():
    # Check if violations already exist
    if Violation.query.count() > 0:
        print(f"Already have {Violation.query.count()} violations in database. Skipping demo log creation.")
    else:
        # Get some students and exams
        students = Student.query.limit(5).all()
        exams = Exam.query.limit(3).all()
        
        if not students:
            print("No students found. Please add students first.")
        elif not exams:
            print("No exams found. Please add exams first.")
        else:
            # Create exam attempts for students
            demo_violations = []
            
            for i, student in enumerate(students):
                for j, exam in enumerate(exams):
                    # Create an exam attempt
                    attempt = ExamAttempt(
                        student_id=student.id,
                        exam_id=exam.id,
                        started_at=datetime.now() - timedelta(days=i, hours=j),
                        submitted_at=datetime.now() - timedelta(days=i, hours=j, minutes=30),
                        percentage=75 + (i * 5),
                        passed=True,
                        behaviour_status="Warning" if i % 2 == 0 else "Good"
                    )
                    db.session.add(attempt)
                    db.session.flush()  # Get the attempt ID
                    
                    # Add some violations for this attempt
                    violation_types = ["face_not_visible", "multiple_faces", "phone_detected", "books_detected"]
                    
                    for k in range(2):  # 2 violations per attempt
                        violation = Violation(
                            attempt_id=attempt.id,
                            violation_type=violation_types[k % len(violation_types)],
                            timestamp=datetime.now() - timedelta(days=i, hours=j, minutes=k * 5),
                            severity="high" if k == 0 else "medium",
                            description=f"Demo violation {k+1} for {student.full_name} in {exam.title}"
                        )
                        demo_violations.append(violation)
            
            for v in demo_violations:
                db.session.add(v)
            
            db.session.commit()
            print(f"Added {len(demo_violations)} demo violations to the database.")
            print(f"Total violations now: {Violation.query.count()}")
