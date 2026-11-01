# ============================================================
# Seed script - creates the default admin, a demo student, and
# sample exams/questions so the project is usable immediately.
# ============================================================
from datetime import datetime, timedelta
from models import Admin, Exam, ExamAttempt, Organization, Question, Student
from extensions import db


def seed_data(app):
    with app.app_context():
        # ---- Admin ----
        if Admin.query.count() == 0:
            admin = Admin(username="admin")
            admin.set_password("admin123")
            db.session.add(admin)
            print("[seed] Created admin account -> admin / admin123")

        # ---- Demo Organizations ----
        if Organization.query.count() == 0:
            organizations = [
                ("Tech Company", "TECH-001", "tech@company.com", "Company", "https://techcorp.example.com", "Silicon Valley, CA", "hr@techcorp.example.com", "active", "tech123"),
                ("Engineering College", "ENG-001", "engg@college.edu", "College", "https://enggcollege.edu", "Bangalore, India", "dean@enggcollege.edu", "active", "engg123"),
                ("University", "UNIV-001", "univ@university.edu", "University", "https://university.edu", "Boston, MA", "contact@university.edu", "active", "univ123"),
            ]
            for name, code, email, org_type, website, location, hr_contact, status, password in organizations:
                org = Organization(
                    name=name,
                    code=code,
                    email=email,
                    phone="1234567890",
                    website=website,
                    location=location,
                    hr_contact=hr_contact,
                    org_type=org_type,
                    status=status,
                )
                org.set_password(password)
                db.session.add(org)
                print(f"[seed] Created demo organization -> {name} ({code}) / {password} ({email})")

        # ---- Demo students (no face data; logs in with id + password) ----
        if Student.query.count() == 0:
            students = [
                ("Demo Student", "CS-S5-001", "student@gmail.com", "B.Tech", "Computer Science", "Semester 5", "student123"),
                ("John Smith", "IT-S3-001", "john@gmail.com", "B.Tech", "Information Technology", "Semester 3", "john123"),
                ("Sarah Johnson", "EC-S6-001", "sarah@gmail.com", "B.Tech", "Electronics", "Semester 6", "sarah123"),
                ("Mike Wilson", "ME-S4-001", "mike@gmail.com", "B.Tech", "Mechanical", "Semester 4", "mike123"),
                ("Emily Davis", "CE-S2-001", "emily@gmail.com", "B.Tech", "Civil", "Semester 2", "emily123"),
                ("Alex Brown", "CS-S1-001", "alex@gmail.com", "B.Tech", "Computer Science", "Semester 1", "alex123"),
                ("Lisa White", "IT-S7-001", "lisa@gmail.com", "B.Tech", "Information Technology", "Semester 7", "lisa123"),
                ("Tom Green", "EC-S8-001", "tom@gmail.com", "B.Tech", "Electronics", "Semester 8", "tom123"),
            ]
            for full_name, student_id, email, course, department, semester, password in students:
                demo = Student(
                    full_name=full_name,
                    student_id=student_id,
                    email=email,
                    course=course,
                    department=department,
                    semester=semester,
                    has_face_data=False,
                )
                demo.set_password(password)
                db.session.add(demo)
                print(f"[seed] Created demo student -> {student_id} / {password} ({email})")

        db.session.commit()

        # ---- Demo exams ----
        if Exam.query.count() == 0:
            e1 = Exam(title="Computer Science - Midterm",
                      subject="Data Structures",
                      course="B.Tech", department="Computer Science",
                      semester="Semester 5", duration_minutes=15,
                      description="Sample CSE midterm examination.",
                      status="active")
            e2 = Exam(title="Algorithms - Quiz",
                      subject="Algorithm Analysis",
                      course="B.Tech", department="Computer Science",
                      semester="Semester 5", duration_minutes=10,
                      description="Short quiz on algorithm analysis.",
                      status="active")
            db.session.add_all([e1, e2])
            db.session.commit()

            qs1 = [
                ("What is the time complexity of binary search?",
                 "O(log n)", "O(n)", "O(n log n)", "O(1)", "A", 2),
                ("Which data structure uses FIFO?",
                 "Stack", "Queue", "Tree", "Graph", "B", 2),
                ("In Python, which keyword defines a function?",
                 "def", "func", "function", "lambda", "A", 1),
            ]
            for text, a, b, c, d, ans, marks in qs1:
                db.session.add(Question(exam_id=e1.id, text=text,
                                        option_a=a, option_b=b, option_c=c, option_d=d,
                                        correct_option=ans, marks=marks))

            qs2 = [
                ("Which algorithm is used to find the shortest path in a graph?",
                 "Dijkstra", "BFS", "QuickSort", "MergeSort", "A", 2),
                ("Big-O of merge sort:",
                 "O(n^2)", "O(n log n)", "O(log n)", "O(n)", "B", 2),
            ]
            for c, a, b, d, e, ans, marks in qs2:
                db.session.add(Question(exam_id=e2.id, text=c,
                                        option_a=a, option_b=b, option_c=d, option_d=e,
                                        correct_option=ans, marks=marks))
            db.session.commit()
            print("[seed] Created demo exams and questions.")

        # ---- Demo exam attempts (results) ----
        if ExamAttempt.query.count() == 0:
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

            if cs_student and exam1:
                attempt1 = ExamAttempt(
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
                )
                db.session.add(attempt1)

            if cs_student and exam2:
                attempt2 = ExamAttempt(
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
                )
                db.session.add(attempt2)

            if it_student and exam1:
                attempt3 = ExamAttempt(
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
                )
                db.session.add(attempt3)

            if ec_student and exam1:
                attempt4 = ExamAttempt(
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
                )
                db.session.add(attempt4)

            if me_student and exam1:
                attempt5 = ExamAttempt(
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
                )
                db.session.add(attempt5)

            if ce_student and exam1:
                attempt6 = ExamAttempt(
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
                )
                db.session.add(attempt6)

            if cs_s1_student and exam1:
                attempt7 = ExamAttempt(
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
                )
                db.session.add(attempt7)

            if it_s7_student and exam2:
                attempt8 = ExamAttempt(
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
                )
                db.session.add(attempt8)

            if ec_s8_student and exam2:
                attempt9 = ExamAttempt(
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
                )
                db.session.add(attempt9)

            db.session.commit()
            print("[seed] Created demo exam attempts/results.")