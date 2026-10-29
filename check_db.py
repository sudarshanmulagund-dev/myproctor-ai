from app import create_app
from models import Student, ExamAttempt

app = create_app()
with app.app_context():
    students = Student.query.all()
    print(f'Total Students: {len(students)}')
    for s in students:
        print(f'{s.student_id} - {s.full_name} - {s.department} - {s.semester}')
    
    attempts = ExamAttempt.query.all()
    print(f'\nTotal Exam Attempts: {len(attempts)}')
