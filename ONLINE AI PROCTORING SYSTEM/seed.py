# ============================================================
# Seed script - creates the default admin, a demo student, and
# sample exams/questions so the project is usable immediately.
# ============================================================
from models import Admin, Exam, Question, Student
from extensions import db


def seed_data(app):
    with app.app_context():
        # ---- Admin ----
        if Admin.query.count() == 0:
            admin = Admin(username="admin")
            admin.set_password("admin123")
            db.session.add(admin)
            print("[seed] Created admin account -> admin / admin123")

        # ---- Demo student (no face data; logs in with id + password) ----
        if Student.query.count() == 0:
            demo = Student(
                full_name="Demo Student",
                student_id="STU0001",
                email="student@college.edu",
                course="B.Tech",
                department="Computer Science",
                semester="Semester 5",
                has_face_data=False,
            )
            demo.set_password("student123")
            db.session.add(demo)
            print("[seed] Created demo student -> STU0001 / student123")

        db.session.commit()

        # ---- Demo exams ----
        if Exam.query.count() == 0:
            e1 = Exam(title="Computer Science - Midterm",
                      course="B.Tech", department="Computer Science",
                      semester="Semester 5", duration_minutes=15,
                      description="Sample CSE midterm examination.",
                      status="active")
            e2 = Exam(title="Algorithms - Quiz",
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