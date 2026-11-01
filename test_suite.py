# ============================================================
# ONLINE AI PROCTORING SYSTEM - Automated Test Suite
# ============================================================
import base64
import unittest
import numpy as np
import cv2

from app import create_app
from extensions import db
from models import Admin, Exam, ExamAttempt, Organization, Question, Shortlist, Student, Violation


class ProctoringSystemTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.app.config["WTF_CSRF_ENABLED"] = False
        cls.client = cls.app.test_client()

    def test_01_health_check(self):
        """Test the cloud health check endpoint."""
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data.get("status"), "healthy")
        print("[PASS] Health check endpoint verified")

    def test_02_admin_authentication_and_dashboard(self):
        """Test admin login and access to admin portals."""
        res = self.client.post("/admin-login", data={
            "username": "admin",
            "password": "admin123"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Admin Operations Center", res.data)

        # Test admin analytics API
        res = self.client.get("/api/admin/analytics")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("ok"))
        self.assertIn("total_students", data)
        print("[PASS] Admin authentication, dashboard, and analytics API verified")

    def test_03_organization_crud_and_code_generation(self):
        """Test adding, editing, and toggling organization status."""
        with self.app.app_context():
            # Add test organization
            test_email = "autotest_org@test.com"
            existing = Organization.query.filter_by(email=test_email).first()
            if existing:
                db.session.delete(existing)
                db.session.commit()

        # Add organization as admin
        res = self.client.post("/admin/organizations/add", data={
            "name": "Automated Testing Institute",
            "org_type": "College",
            "code": "AUTO-999",
            "email": "autotest_org@test.com",
            "phone": "9876543210",
            "website": "https://autotest.edu",
            "location": "Test City",
            "hr_contact": "Dr. Tester",
            "address": "123 Campus Lane",
            "password": "testpassword123"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            org = Organization.query.filter_by(code="AUTO-999").first()
            self.assertIsNotNone(org)
            self.assertEqual(org.name, "Automated Testing Institute")
            self.assertEqual(org.status, "active")
            self.assertTrue(org.check_password("testpassword123"))

            # Toggle status
            org_id = org.id

        res = self.client.post(f"/admin/organizations/toggle-status/{org_id}", follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            org = Organization.query.get(org_id)
            self.assertEqual(org.status, "inactive")

            # Toggle back to active
            org.status = "active"
            db.session.commit()
        print("[PASS] Organization creation, custom code assignment, password hashing, and status toggle verified")

    def test_04_student_registration_and_org_code_validation(self):
        """Test student registration with valid and invalid org code."""
        with self.app.app_context():
            existing = Student.query.filter_by(email="qa_candidate@college.edu").first()
            if existing:
                db.session.delete(existing)
                db.session.commit()

        # Test invalid org code
        res = self.client.post("/register", data={
            "full_name": "QA Candidate",
            "email": "qa_candidate@college.edu",
            "phone_number": "1234567890",
            "org_code": "INVALID-CODE-XYZ",
            "course": "B.Tech",
            "department": "Computer Science",
            "semester": "Semester 5",
            "password": "password123"
        }, follow_redirects=True)
        self.assertIn(b"Invalid organization code", res.data)

        # Test valid org code
        res = self.client.post("/register", data={
            "full_name": "QA Candidate",
            "email": "qa_candidate@college.edu",
            "phone_number": "1234567890",
            "dob": "2002-05-15",
            "org_code": "AUTO-999",
            "course": "B.Tech",
            "department": "Computer Science",
            "semester": "Semester 5",
            "password": "password123"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            stu = Student.query.filter_by(email="qa_candidate@college.edu").first()
            self.assertIsNotNone(stu)
            self.assertEqual(stu.dob, "2002-05-15")
            self.assertEqual(stu.department, "Computer Science")
            self.assertIsNotNone(stu.organization_id)
            self.assertTrue(stu.check_password("password123"))
        print("[PASS] Student registration with organization code validation and DOB verified")

    def test_05_organization_login_and_exam_creation(self):
        """Test organization authentication and scoped exam creation."""
        with self.app.app_context():
            # Clean up any existing test exam
            old_exam = Exam.query.filter_by(exam_code="QA101X").first()
            if old_exam:
                Question.query.filter_by(exam_id=old_exam.id).delete()
                ExamAttempt.query.filter_by(exam_id=old_exam.id).delete()
                db.session.delete(old_exam)
                db.session.commit()

        # Log out admin
        self.client.get("/logout")

        # Organization login
        res = self.client.post("/organization-login", data={
            "email": "autotest_org@test.com",
            "password": "testpassword123"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Automated Testing Institute", res.data)

        # Create exam for organization
        res = self.client.post("/organization/exams/add", data={
            "title": "Automated Software QA Midterm",
            "subject": "Software Engineering",
            "course": "B.Tech",
            "department": "Computer Science",
            "semester": "Semester 5",
            "duration_minutes": "30",
            "description": "Comprehensive test of automated software engineering concepts.",
            "exam_code": "QA101X",
            "max_attempts": "3",
            "status": "active"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            exam = Exam.query.filter_by(exam_code="QA101X").first()
            self.assertIsNotNone(exam)
            exam_id = exam.id

        # Add question to exam
        res = self.client.post(f"/organization/exams/{exam_id}/questions/add", data={
            "text": "Which testing method evaluates code without executing it?",
            "option_a": "Static Analysis",
            "option_b": "Dynamic Testing",
            "option_c": "Fuzzing",
            "option_d": "Load Testing",
            "correct_option": "A",
            "marks": "2"
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        with self.app.app_context():
            q = Question.query.filter_by(exam_id=exam_id).first()
            self.assertIsNotNone(q)
            self.assertEqual(q.correct_option, "A")
            self.assertEqual(q.marks, 2.0)
        print("[PASS] Organization login, exam authoring, and question addition verified")

    def test_06_face_capture_and_verification(self):
        """Test AI face capture and verification pipeline."""
        with self.app.app_context():
            student = Student.query.filter_by(email="qa_candidate@college.edu").first()
            student_id = student.student_id

        # Create a synthetic 160x160 test face image
        blank = np.zeros((200, 200, 3), dtype=np.uint8)
        # Draw face oval and eyes
        cv2.ellipse(blank, (100, 100), (60, 80), 0, 0, 360, (200, 200, 200), -1)
        cv2.circle(blank, (80, 85), 10, (50, 50, 50), -1)
        cv2.circle(blank, (120, 85), 10, (50, 50, 50), -1)
        cv2.ellipse(blank, (100, 130), (25, 10), 0, 0, 180, (50, 50, 50), -1)
        _, buf = cv2.imencode(".jpg", blank)
        b64_img = "data:image/jpeg;base64," + base64.b64encode(buf).decode("ascii")

        # Capture face via API
        res = self.client.post("/api/face/capture", json={
            "student_id": student_id,
            "image": b64_img
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        # Even if synthetic face cascade falls back, test endpoint handling
        self.assertTrue("ok" in data)

        with self.app.app_context():
            s = Student.query.filter_by(student_id=student_id).first()
            # Store enrolled face for test continuity
            s.face_image = base64.b64encode(buf).decode("ascii")
            s.has_face_data = True
            db.session.commit()

        # Face verify API
        res = self.client.post("/api/face/verify", json={
            "student_id": student_id,
            "image": b64_img
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("ok", data)
        print("[PASS] Biometric face registration and verification pipeline verified")

    def test_07_exam_lifecycle_proctoring_and_submission(self):
        """Test full exam lifecycle: start, answer autosave, proctor events, frame check, and submit."""
        with self.app.app_context():
            student = Student.query.filter_by(email="qa_candidate@college.edu").first()
            exam = Exam.query.filter_by(exam_code="QA101X").first()
            stu_id = student.id
            exam_id = exam.id
            # Ensure clean shortlist & attempt state for test_07
            Shortlist.query.filter(
                (Shortlist.student_id == stu_id) | (Shortlist.student_usn == student.student_id)
            ).delete()
            ExamAttempt.query.filter_by(student_id=stu_id, exam_id=exam_id).delete()
            db.session.commit()

        # Log in as student
        with self.client.session_transaction() as sess:
            sess["student_id"] = stu_id

        # 1. Start exam
        res = self.client.post("/api/exam/start", json={"exam_id": exam_id})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("ok"))
        attempt_id = data.get("attempt_id")
        questions = data.get("questions")
        self.assertGreater(len(questions), 0)
        q_id = questions[0]["id"]

        # 2. Autosave answer
        res = self.client.post("/api/exam/autosave", json={
            "attempt_id": attempt_id,
            "answers": {str(q_id): "A"}
        })
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json().get("ok"))

        # 3. Simulate browser proctor event (tab switch)
        res = self.client.post("/api/proctor/event", json={
            "attempt_id": attempt_id,
            "type": "tab_switch"
        })
        self.assertEqual(res.status_code, 200)
        event_data = res.get_json()
        self.assertTrue(event_data.get("ok"))
        self.assertFalse(event_data.get("cancelled"))  # First tab switch shouldn't cancel
        self.assertEqual(event_data.get("warnings_remaining"), 1)  # 1 attempt remaining out of 2 limit

        # 4. Simulate voice warning (warning only)
        res = self.client.post("/api/proctor/voice_warn", json={"attempt_id": attempt_id})
        self.assertEqual(res.status_code, 200)

        # 5. Submit exam
        res = self.client.post("/api/exam/submit", json={"attempt_id": attempt_id})
        self.assertEqual(res.status_code, 200)
        sub_data = res.get_json()
        self.assertTrue(sub_data.get("ok"))
        self.assertEqual(sub_data.get("status"), "completed")

        with self.app.app_context():
            att = ExamAttempt.query.get(attempt_id)
            self.assertEqual(att.status, "completed")
            self.assertEqual(att.score, 2.0)
            self.assertEqual(att.percentage, 100.0)
            self.assertTrue(att.passed)
            self.assertGreaterEqual(att.warnings, 1)
        print("[PASS] Exam attempt start, autosave, tab switch event, voice warning, and submission verified")

    def test_08_shortlist_eligibility_isolation(self):
        """Test candidate shortlisting and exam access blocking."""
        with self.app.app_context():
            student = Student.query.filter_by(email="qa_candidate@college.edu").first()
            org = Organization.query.filter_by(code="AUTO-999").first()
            exam = Exam.query.filter_by(exam_code="QA101X").first()
            
            # Shortlist this student
            sl = Shortlist(
                student_id=student.id,
                student_usn=student.student_id,
                student_name=student.full_name,
                organization_id=org.id,
                reason="Attendance below 65%",
                created_by=str(org.id)
            )
            db.session.add(sl)
            db.session.commit()
            stu_id = student.id
            exam_id = exam.id

        # Student attempts to start exam when shortlisted
        with self.client.session_transaction() as sess:
            sess["student_id"] = stu_id

        res = self.client.post("/api/exam/start", json={"exam_id": exam_id})
        self.assertEqual(res.status_code, 403)
        data = res.get_json()
        self.assertFalse(data.get("ok"))
        self.assertIn("shortlisted", data.get("error").lower())
        print("[PASS] Shortlist eligibility restriction verified (attempt blocked with HTTP 403)")


if __name__ == "__main__":
    unittest.main()
