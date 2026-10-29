import random
from datetime import datetime, timedelta
from app import app
from extensions import db
from models import Student, Exam, ExamAttempt, Violation

def seed_demo_violations():
    with app.app_context():
        students = Student.query.all()
        exams = Exam.query.all()
        
        if not students:
            print("No students found.")
            return
            
        print(f"Found {len(students)} students.")
        
        # Mapping of violation types, messages, severity, weights
        violation_catalog = [
            {
                "type": "phone_detected",
                "message": "Mobile phone detected in frame. Electronic devices prohibited.",
                "severity": "critical",
                "weight": 5.0
            },
            {
                "type": "multiple_faces",
                "message": "Multiple faces detected in camera frame. Unauthorized person present.",
                "severity": "critical",
                "weight": 4.5
            },
            {
                "type": "face_missing",
                "message": "Student face not detected. Please remain in front of the camera.",
                "severity": "warning",
                "weight": 2.0
            },
            {
                "type": "tab_switch",
                "message": "Browser tab switched or window lost focus during examination.",
                "severity": "warning",
                "weight": 3.0
            },
            {
                "type": "gaze_deviation",
                "message": "Prolonged eye gaze deviation away from examination screen.",
                "severity": "warning",
                "weight": 2.0
            },
            {
                "type": "fullscreen_exit",
                "message": "Student exited fullscreen examination security mode.",
                "severity": "warning",
                "weight": 2.0
            },
            {
                "type": "audio_noise",
                "message": "Suspicious conversation or background speech detected.",
                "severity": "warning",
                "weight": 2.5
            },
            {
                "type": "books_detected",
                "message": "Unauthorized notes or study materials detected on desk.",
                "severity": "critical",
                "weight": 4.0
            }
        ]

        total_new_violations = 0

        for student in students:
            existing_violations = Violation.query.join(ExamAttempt).filter(ExamAttempt.student_id == student.id).count()
            
            # If student already has substantial violations (e.g. CS-S7-001 with 52 or CS-S5-002 with 10), we can keep or add a few fresh ones if needed.
            # For students with 0 or few violations, generate realistic demo activity!
            if existing_violations >= 5:
                print(f"Student {student.student_id} ({student.department}) already has {existing_violations} violations. Skipping.")
                continue

            # Find or create an attempt for this student
            attempt = ExamAttempt.query.filter_by(student_id=student.id).first()
            if not attempt:
                # Find matching or fallback exam
                exam = Exam.query.filter_by(department=student.department).first() or exams[0]
                attempt = ExamAttempt(
                    student_id=student.id,
                    exam_id=exam.id,
                    started_at=datetime.utcnow() - timedelta(hours=random.randint(2, 48)),
                    submitted_at=datetime.utcnow() - timedelta(hours=random.randint(1, 2)),
                    percentage=random.choice([62.5, 74.0, 81.5, 58.0, 69.0]),
                    passed=True,
                    status="completed",
                    behaviour_status="Warning",
                    warnings=random.randint(2, 6),
                    cheating_score=random.uniform(15.0, 48.0)
                )
                db.session.add(attempt)
                db.session.flush()

            # Generate 4 to 8 diverse violations for this student
            num_violations = random.randint(4, 9)
            chosen_samples = random.sample(violation_catalog, min(num_violations, len(violation_catalog)))
            # If we need more, add random choices
            while len(chosen_samples) < num_violations:
                chosen_samples.append(random.choice(violation_catalog))

            base_time = attempt.started_at or (datetime.utcnow() - timedelta(hours=5))

            for idx, sample in enumerate(chosen_samples):
                v_time = base_time + timedelta(minutes=idx * random.randint(2, 5) + random.randint(1, 3))
                viol = Violation(
                    attempt_id=attempt.id,
                    violation_type=sample["type"],
                    message=sample["message"],
                    severity=sample["severity"],
                    weight=sample["weight"],
                    timestamp=v_time
                )
                db.session.add(viol)
                total_new_violations += 1

            # Update attempt behaviour
            attempt.behaviour_status = "Warning" if num_violations < 7 else "Cancelled"
            attempt.warnings = max(attempt.warnings or 0, num_violations)

        db.session.commit()
        print(f"Successfully added {total_new_violations} demo violations across all branches!")

if __name__ == "__main__":
    seed_demo_violations()
