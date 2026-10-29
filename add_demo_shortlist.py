"""
Add demo shortlist data to test folder preview
"""
from app import create_app
from extensions import db
from models import Student, Shortlist

app = create_app()

with app.app_context():
    # Clear existing shortlist
    Shortlist.query.delete()
    db.session.commit()
    
    # Get students from different branches and semesters
    students = Student.query.all()
    
    if not students:
        print("No students found. Please add students first.")
        exit()
    
    # Group students by branch and semester
    branch_semester_students = {}
    for student in students:
        branch = student.department or 'Other'
        semester = student.semester or 'Unknown'
        
        if branch not in branch_semester_students:
            branch_semester_students[branch] = {}
        if semester not in branch_semester_students[branch]:
            branch_semester_students[branch][semester] = []
        
        branch_semester_students[branch][semester].append(student)
    
    # Add shortlist entries
    reasons = [
        "Attendance < 60%",
        "Not registered for exam",
        "Fee not paid",
        "Disciplinary action",
        "Other"
    ]
    
    count = 0
    for branch, semesters in branch_semester_students.items():
        for semester, students_list in semesters.items():
            # Shortlist 2-3 students per semester
            for i, student in enumerate(students_list[:3]):
                shortlist = Shortlist(
                    student_id=student.id,
                    reason=reasons[i % len(reasons)],
                    created_by="demo"
                )
                db.session.add(shortlist)
                count += 1
    
    db.session.commit()
    
    print(f"Added {count} demo shortlist entries")
    print(f"Branches: {list(branch_semester_students.keys())}")
    
    for branch, semesters in branch_semester_students.items():
        print(f"\n{branch}:")
        for semester, students_list in semesters.items():
            shortlisted = min(3, len(students_list))
            print(f"  {semester}: {shortlisted} students shortlisted")
