from app import app
from extensions import db
from models import Violation, ExamAttempt, Student

with app.app_context():
    violations = Violation.query.all()
    print(f"Total violations: {len(violations)}")
    
    for i, v in enumerate(violations[:10]):  # Check first 10
        print(f"\nViolation {i+1}:")
        print(f"  ID: {v.id}")
        print(f"  Type: {v.violation_type}")
        print(f"  Timestamp: {v.timestamp}")
        print(f"  Attempt ID: {v.attempt_id}")
        
        if v.attempt:
            print(f"  Attempt exists: Yes")
            print(f"  Attempt ID: {v.attempt.id}")
            print(f"  Attempt student ID: {v.attempt.student_id}")
            
            if v.attempt.student:
                print(f"  Student exists: Yes")
                print(f"  Student name: {v.attempt.student.full_name}")
                print(f"  Student department: {v.attempt.student.department}")
            else:
                print(f"  Student exists: No")
        else:
            print(f"  Attempt exists: No")
