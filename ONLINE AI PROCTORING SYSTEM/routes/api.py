# ============================================================
# AI technology / proctoring API endpoints (AJAX JSON)
# ============================================================
import time

from flask import Blueprint, current_app, jsonify, request, session

from ai.face_engine import FaceEngine
from ai.proctor import Proctor
from ai.voice import voice_detector
from extensions import db
from models import ADMIN_SESSION_KEY, Answer, Exam, ExamAttempt, Question, STUDENT_SESSION_KEY, Student, Violation

api_bp = Blueprint("api", __name__)

# A single shared face engine instance
face_engine = FaceEngine()


def _student_from_session():
    sid = session.get(STUDENT_SESSION_KEY)
    if not sid:
        return None
    return Student.query.get(sid)


# ============================================================
# FACE: registration capture
# ============================================================
@api_bp.route("/api/face/capture", methods=["POST"])
def face_capture():
    data = request.get_json(silent=True) or {}
    student_id = (data.get("student_id") or "").strip()
    image = data.get("image", "")

    student = Student.query.filter_by(student_id=student_id).first()
    if not student:
        return jsonify({"ok": False, "error": "Student not found"}), 404

    frame = face_engine.frame_from_b64(image)
    if frame is None:
        return jsonify({"ok": False, "error": "Invalid image"})

    stored, err = face_engine.best_face_b64(frame)
    if stored is None:
        return jsonify({"ok": False, "error": "No face detected. Please face the camera."})

    student.face_image = stored
    student.has_face_data = True
    db.session.commit()
    return jsonify({"ok": True, "message": "Face saved successfully."})


# ============================================================
# FACE: verification at login (LBPH face recognition)
# ============================================================
@api_bp.route("/api/face/verify", methods=["POST"])
def face_verify():
    data = request.get_json(silent=True) or {}
    student_id = (data.get("student_id") or "").strip()
    image = data.get("image", "")

    student = Student.query.filter_by(student_id=student_id).first()
    if not student or not student.face_image:
        return jsonify({"ok": False, "error": "No face data registered for this student."})

    # Build recognizer over all enrolled students
    samples = [(s.face_image, i) for i, s in enumerate(Student.query.all()) if s.face_image]
    if not samples:
        return jsonify({"ok": False, "error": "No enrolled faces available."})

    # capture current face from the submitted frame
    frame = face_engine.frame_from_b64(image)
    if frame is None:
        return jsonify({"ok": False, "error": "Invalid image"})
    live_face, err = face_engine.best_face_b64(frame)
    if live_face is None:
        return jsonify({"ok": False, "error": "No face detected. Please look at the camera."})

    try:
        recognizer = FaceEngine.build_recognizer(samples)
        label, confidence, ok = FaceEngine.verify(recognizer, live_face)
    except Exception as exc:
        return jsonify({"ok": False, "error": "Recognition error: %s" % exc})

    # label maps back to student id
    students = [s for s in Student.query.all() if s.face_image]
    if label < 0 or label >= len(students):
        return jsonify({"ok": False, "error": "Face not recognised."})

    matched = students[label]
    if ok and matched.student_id == student.student_id:
        return jsonify({"ok": True, "message": "Face verified. Identity confirmed."})
    return jsonify({"ok": False, "error": "Face does not match the registered student identity."})


# ============================================================
# EXAM: start attempt -> returns attempt + randomized questions
# ============================================================
@api_bp.route("/api/exam/start", methods=["POST"])
def exam_start():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False, "error": "Not authenticated."}), 401

    data = request.get_json(silent=True) or {}
    exam_id = data.get("exam_id")
    exam = Exam.query.get(exam_id)
    if not exam or exam.status != "active":
        return jsonify({"ok": False, "error": "Exam not available."}), 404

    # Do not create duplicate attempts - reuse an existing in-progress one
    attempt = ExamAttempt.query.filter_by(student_id=student.id, exam_id=exam.id,
                                          status="in_progress").first()
    created = False
    if not attempt:
        attempt = ExamAttempt(student_id=student.id, exam_id=exam.id, status="in_progress")
        db.session.add(attempt)
        db.session.commit()
        created = True

    # Deterministic randomisation seeded by attempt.id so reloads stay stable
    import random
    questions = list(exam.questions)
    rng = random.Random(attempt.id)
    rng.shuffle(questions)

    payload = []
    for q in questions:
        options = [("A", q.option_a), ("B", q.option_b), ("C", q.option_c), ("D", q.option_d)]
        rng.shuffle(options)
        payload.append({
            "id": q.id,
            "text": q.text,
            "options": [{"key": k, "text": t} for k, t in options],
            "marks": q.marks,
        })

    return jsonify({
        "ok": True,
        "attempt_id": attempt.id,
        "created": created,
        "exam": {"id": exam.id, "title": exam.title, "course": exam.course},
        "duration_minutes": exam.duration_minutes,
        "total": len(questions),
        "questions": payload,
    })


# ============================================================
# EXAM: autosave answers
# ============================================================
@api_bp.route("/api/exam/autosave", methods=["POST"])
def exam_autosave():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False}), 401
    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    answers = data.get("answers") or {}

    attempt = ExamAttempt.query.get(attempt_id)
    if not attempt or attempt.student_id != student.id:
        return jsonify({"ok": False}), 404

    # upsert answers
    for question_id, option in answers.items():
        if option not in ("A", "B", "C", "D"):
            continue
        existing = Answer.query.filter_by(attempt_id=attempt.id,
                                          question_id=int(question_id)).first()
        if existing:
            existing.selected_option = option
        else:
            db.session.add(Answer(attempt_id=attempt.id,
                                  question_id=int(question_id),
                                  selected_option=option))
    db.session.commit()
    return jsonify({"ok": True})


# ============================================================
# EXAM: submit -> instant score calculation
# ============================================================
@api_bp.route("/api/exam/submit", methods=["POST"])
def exam_submit():
    sid = session.get(STUDENT_SESSION_KEY)
    if not sid:
        return jsonify({"ok": False, "error": "Not authenticated."}), 401

    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    auto_stop = data.get("auto", False)
    cancel = data.get("cancel", False)

    attempt = ExamAttempt.query.get(attempt_id)
    if not attempt or attempt.student_id != sid:
        return jsonify({"ok": False, "error": "Attempt not found."}), 404

    if attempt.status in ("completed", "cancelled"):
        return jsonify({"ok": True, "attempt_id": attempt.id, "status": attempt.status})

    exam = Exam.query.get(attempt.exam_id)
    total = 0.0
    obtained = 0.0
    correct = 0
    for ans in attempt.answers:
        q = Question.query.get(ans.question_id)
        if not q:
            continue
        total += q.marks
        if ans.selected_option and ans.selected_option == q.correct_option:
            obtained += q.marks
            correct += 1

    from datetime import datetime
    attempt.submitted_at = datetime.utcnow()
    attempt.score = round(obtained, 2)
    attempt.percentage = round((obtained / total * 100), 2) if total else 0
    attempt.passed = attempt.percentage >= 40.0

    # Behaviour status from violation history
    violations = Violation.query.filter_by(attempt_id=attempt.id).all()
    weights = [v.weight for v in violations]
    attempt.cheating_score = Proctor.compute_cheating_score(weights)
    attempt.warnings = len(violations)

    if data.get("cancel") or len(violations) >= 3:
        attempt.status = "cancelled"
        attempt.behaviour_status = "Cancelled"
    else:
        attempt.status = "completed"
        attempt.behaviour_status = "Warning" if attempt.warnings > 0 else "Good"

    db.session.commit()
    return jsonify({"ok": True, "attempt_id": attempt.id, "status": attempt.status})


# ============================================================
# PROCTOR: browser-side events (tab/fullscreen/minimize/voice)
# ============================================================
@api_bp.route("/api/proctor/event", methods=["POST"])
def proctor_event():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False}), 401

    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    vtype = data.get("type", "tab_switch")

    attempt = ExamAttempt.query.get(attempt_id)
    if not attempt or attempt.student_id != student.id:
        return jsonify({"ok": False}), 404

    if attempt.status in ("cancelled", "completed"):
        return jsonify({"ok": True, "cancelled": attempt.status == "cancelled"})

    p = Proctor(attempt)
    violation = p._build(vtype)

    v = Violation(attempt_id=attempt.id,
                  violation_type=violation["type"],
                  message=violation["message"],
                  severity=violation["severity"],
                  weight=violation["weight"])
    db.session.add(v)
    db.session.commit()

    total_violations = Violation.query.filter_by(attempt_id=attempt.id).count()
    attempt.warnings = total_violations
    db.session.commit()

    cancelled, remaining, text = p.apply_event(violation, total_violations - 1, violation_type=vtype)
    if cancelled and attempt.status != "cancelled":
        attempt.status = "cancelled"
        attempt.behaviour_status = "Cancelled"
        weights = [x.weight for x in attempt.violations]
        attempt.cheating_score = Proctor.compute_cheating_score(weights)
        db.session.commit()

    return jsonify({
        "ok": True,
        "cancelled": cancelled,
        "warnings_remaining": remaining,
        "alert": violation["message"],
        "status_text": text,
        "cheating_score": attempt.cheating_score,
    })


# ============================================================
# PROCTOR: camera frame analysis (OpenCV / MediaPipe)
# ============================================================
@api_bp.route("/api/proctor/frame", methods=["POST"])
def proctor_frame():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False}), 401

    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    image = data.get("image", "")

    attempt = ExamAttempt.query.get(attempt_id)
    if not attempt or attempt.student_id != student.id:
        return jsonify({"ok": False}), 404

    if attempt.status in ("cancelled", "completed"):
        return jsonify({"ok": True, "cancelled": attempt.status == "cancelled", "alerts": []})

    frame = face_engine.frame_from_b64(image)
    if frame is None:
        return jsonify({"ok": False, "error": "bad frame"})

    analysis = face_engine.analyze(image)
    p = Proctor(attempt)
    # identity verification (face recognition) continuously
    face_ok = True
    if student.has_face_data:
        try:
            samples = [(s.face_image, i) for i, s in enumerate(Student.query.all()) if s.face_image]
            recognizer = FaceEngine.build_recognizer(samples)
            live, err = face_engine.best_face_b64(frame)
            if live:
                label, conf, ok = FaceEngine.verify(recognizer, live)
                students = [s for s in Student.query.all() if s.face_image]
                if label < len(students) and (ok or students[label].student_id == student.student_id):
                    face_ok = True
                else:
                    face_ok = False
        except Exception:
            face_ok = True

    violations = p.evaluate_frame(analysis, face_ok=face_ok)
    # Persist gaze/identity bad-count state immediately so it carries over
    # to the next frame even if no violation is fired this round.
    db.session.commit()
    alerts = []
    cancelled = False
    if violations:
        # log the first violation from this frame
        for v in violations:
            vrec = Violation(attempt_id=attempt.id,
                             violation_type=v["type"],
                             message=v["message"],
                             severity=v["severity"],
                             weight=v["weight"])
            db.session.add(vrec)
        attempt.warnings += 1
        db.session.commit()
        final_weights = [x.weight for x in attempt.violations]
        attempt.cheating_score = Proctor.compute_cheating_score(final_weights)
        db.session.commit()
        att_viol = Violation.query.filter_by(attempt_id=attempt.id).count()
        for v in violations:
            cancelled, remaining, text = p.apply_event({"weight": 1}, att_viol - 1, violation_type=v["type"])
            if cancelled:
                break

        # build alert for the most specific violation
        first = violations[0]
        alerts.append({"severity": first["severity"], "message": first["message"]})

    if cancelled:
        attempt.status = "cancelled"
        attempt.behaviour_status = "Cancelled"
        db.session.commit()

    return jsonify({
        "ok": True,
        "cancelled": cancelled,
        "alerts": alerts,
        "face_count": analysis.get("face_count", 0),
        "gaze_ok": analysis.get("gaze_ok", True),
        "head_offset": analysis.get("head_offset", 0),
    })


# ============================================================
# VOICE detection request (polled by browser)
# ============================================================
@api_bp.route("/api/proctor/voice", methods=["GET"])
def proctor_voice():
    if not voice_detector.available:
        return jsonify({"ok": True, "available": False, "detected": False})
    speech, text = voice_detector.listen()
    if speech:
        student = _student_from_session()
        attempt_id = request.args.get("attempt_id")
        if student and attempt_id:
            attempt = ExamAttempt.query.get(attempt_id)
            if attempt and attempt.student_id == student.id and attempt.status == "in_progress":
                v = Violation(attempt_id=attempt.id,
                              violation_type="voice_detected",
                              message="Voice detected. Talking is not allowed during the exam.",
                              severity="warning", weight=3.0)
                db.session.add(v)
                attempt.warnings += 1
                db.session.commit()
        return jsonify({"ok": True, "available": True, "detected": True})
    return jsonify({"ok": True, "available": True, "detected": False})


# ============================================================
# ANALYTICS data (admin)
# ============================================================
@api_bp.route("/api/admin/analytics", methods=["GET"])
def admin_analytics():
    if ADMIN_SESSION_KEY not in session:
        return jsonify({"ok": False}), 401

    from datetime import datetime, timedelta
    from sqlalchemy import func

    attempts = ExamAttempt.query.all()
    total_students = Student.query.count()
    total_exams = Exam.query.count()
    total_attempts = len(attempts)
    avg_score = round(sum(a.percentage for a in attempts) / total_attempts, 2) if total_attempts else 0
    warnings = sum(a.warnings for a in attempts)
    cancelled = sum(1 for a in attempts if a.status == "cancelled")

    # pass/fail
    passed = sum(1 for a in attempts if a.percentage >= 40)
    failed = total_attempts - passed

    # violations by type (last 7 days)
    since = datetime.utcnow() - timedelta(days=7)
    type_counts = {}
    for v in Violation.query.filter(Violation.timestamp >= since).all():
        type_counts[v.violation_type] = type_counts.get(v.violation_type, 0) + 1
    type_labels = list(type_counts.keys())
    type_values = list(type_counts.values())

    # behaviour distribution
    behaviour = {"Good": 0, "Warning": 0, "Cancelled": 0}
    for a in attempts:
        behaviour[a.behaviour_status] = behaviour.get(a.behaviour_status, 0) + 1

    return jsonify({
        "ok": True,
        "total_students": total_students,
        "total_exams": total_exams,
        "total_attempts": total_attempts,
        "avg_score": avg_score,
        "warnings": warnings,
        "cancelled": cancelled,
        "passed": passed,
        "failed": failed,
        "behaviour": behaviour,
        "type_labels": type_labels,
        "type_values": type_values,
    })