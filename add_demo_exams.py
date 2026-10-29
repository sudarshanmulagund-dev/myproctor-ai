from app import app
from extensions import db
from models import Exam

with app.app_context():
    existing_count = Exam.query.count()
    print(f"Currently have {existing_count} exams in database.")
    
    demo_exams = [
        # Computer Science - Multiple Semesters
        Exam(
            title="Programming Fundamentals",
            subject="C Programming",
            course="B.Tech",
            department="Computer Science",
            semester="Semester 1",
            duration_minutes=60,
            description="Basic C programming concepts, loops, and functions.",
            exam_code="CS101",
            status="active"
        ),
        Exam(
            title="Data Structures Final Exam",
            subject="Data Structures",
            course="B.Tech",
            department="Computer Science",
            semester="Semester 3",
            duration_minutes=60,
            description="Comprehensive exam on arrays, linked lists, trees, and graphs.",
            exam_code="DS101",
            status="active"
        ),
        Exam(
            title="Operating Systems Midterm",
            subject="Operating Systems",
            course="B.Tech",
            department="Computer Science",
            semester="Semester 5",
            duration_minutes=45,
            description="Test on process management, memory management, and file systems.",
            exam_code="OS201",
            status="active"
        ),
        Exam(
            title="Machine Learning",
            subject="Artificial Intelligence",
            course="B.Tech",
            department="Computer Science",
            semester="Semester 7",
            duration_minutes=90,
            description="Neural networks, deep learning, and ML algorithms.",
            exam_code="ML701",
            status="active"
        ),
        # Information Technology - Multiple Semesters
        Exam(
            title="Web Technologies",
            subject="Web Development",
            course="B.Tech",
            department="Information Technology",
            semester="Semester 2",
            duration_minutes=60,
            description="HTML, CSS, JavaScript, and React basics.",
            exam_code="WT201",
            status="active"
        ),
        Exam(
            title="Database Management Systems",
            subject="Database Systems",
            course="B.Tech",
            department="Information Technology",
            semester="Semester 4",
            duration_minutes=90,
            description="SQL queries, normalization, and database design concepts.",
            exam_code="DB301",
            status="active"
        ),
        Exam(
            title="Cloud Computing",
            subject="Cloud Architecture",
            course="B.Tech",
            department="Information Technology",
            semester="Semester 6",
            duration_minutes=75,
            description="AWS, Azure, and cloud deployment strategies.",
            exam_code="CC601",
            status="active"
        ),
        # Electronics - Multiple Semesters
        Exam(
            title="Basic Electronics",
            subject="Electronic Devices",
            course="B.Tech",
            department="Electronics",
            semester="Semester 2",
            duration_minutes=45,
            description="Diodes, transistors, and basic circuits.",
            exam_code="BE201",
            status="active"
        ),
        Exam(
            title="Digital Electronics Quiz",
            subject="Digital Electronics",
            course="B.Tech",
            department="Electronics",
            semester="Semester 3",
            duration_minutes=30,
            description="Logic gates, flip-flops, and sequential circuits.",
            exam_code="DE401",
            status="active"
        ),
        Exam(
            title="Microprocessors",
            subject="Microcontroller Systems",
            course="B.Tech",
            department="Electronics",
            semester="Semester 5",
            duration_minutes=60,
            description="8085, 8086, ARM architecture and programming.",
            exam_code="MP501",
            status="active"
        ),
        # Mechanical - Multiple Semesters
        Exam(
            title="Engineering Graphics",
            subject="Engineering Drawing",
            course="B.Tech",
            department="Mechanical",
            semester="Semester 1",
            duration_minutes=90,
            description="Orthographic projection, isometric views, and CAD.",
            exam_code="EG101",
            status="active"
        ),
        Exam(
            title="Mechanics of Materials",
            subject="Engineering Mechanics",
            course="B.Tech",
            department="Mechanical",
            semester="Semester 4",
            duration_minutes=60,
            description="Stress, strain, and material properties.",
            exam_code="EM501",
            status="active"
        ),
        Exam(
            title="Thermodynamics",
            subject="Heat Transfer",
            course="B.Tech",
            department="Mechanical",
            semester="Semester 6",
            duration_minutes=75,
            description="Laws of thermodynamics and heat transfer mechanisms.",
            exam_code="TD601",
            status="active"
        ),
        # Civil - Multiple Semesters
        Exam(
            title="Surveying",
            subject="Surveying and Leveling",
            course="B.Tech",
            department="Civil",
            semester="Semester 3",
            duration_minutes=60,
            description="Total station, GPS, and surveying techniques.",
            exam_code="SV301",
            status="active"
        ),
        Exam(
            title="Structural Analysis",
            subject="Civil Engineering",
            course="B.Tech",
            department="Civil",
            semester="Semester 5",
            duration_minutes=75,
            description="Analysis of beams, frames, and trusses.",
            exam_code="SA601",
            status="active"
        ),
        Exam(
            title="Construction Management",
            subject="Project Management",
            course="B.Tech",
            department="Civil",
            semester="Semester 7",
            duration_minutes=90,
            description="Construction planning, scheduling, and cost estimation.",
            exam_code="CM701",
            status="active"
        ),
    ]
    
    added_count = 0
    for exam in demo_exams:
        # Check if exam with same code already exists
        if not Exam.query.filter_by(exam_code=exam.exam_code).first():
            db.session.add(exam)
            added_count += 1
    
    db.session.commit()
    print(f"Added {added_count} new demo exams to the database.")
    print(f"Total exams now: {Exam.query.count()}")
