from app import create_app
from models import Student, ExamAttempt

app = create_app()
with app.app_context():
    students = Student.query.all()
    print(f'Total Students: {len(students)}\n')
    
    for s in students:
        attempts = ExamAttempt.query.filter_by(student_id=s.id).all()
        print(f'{s.student_id} - {s.full_name} - {s.department} - {s.semester} - {len(attempts)} attempts')
