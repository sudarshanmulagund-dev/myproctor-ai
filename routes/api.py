# ============================================================
# AI technology / proctoring API endpoints (AJAX JSON)
# ============================================================
import time

from flask import Blueprint, current_app, jsonify, request, session

from ai.face_engine import FaceEngine
from ai.proctor import Proctor
from ai.voice import voice_detector
from extensions import db
from models import ADMIN_SESSION_KEY, Answer, Exam, ExamAttempt, Question, Shortlist, STUDENT_SESSION_KEY, Student, Violation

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

    # Check if this face already matches any existing student
    existing_students = Student.query.filter(Student.face_image.isnot(None)).all()
    if existing_students:
        samples = [(s.face_image, i) for i, s in enumerate(existing_students)]
        recognizer = FaceEngine.build_recognizer(samples)
        label, confidence, ok = FaceEngine.verify(recognizer, stored, threshold=50.0)
        
        print(f"[Face Capture] Checking for duplicate face - Label: {label}, Confidence: {confidence}, OK: {ok}")
        
        # If face matches an existing student (and it's not the same student)
        if ok and label < len(existing_students):
            matched_student = existing_students[label]
            if matched_student.id != student.id:
                print(f"[Face Capture] Face already registered to student: {matched_student.student_id}")
                return jsonify({
                    "ok": False,
                    "error": f"This face is already registered to student {matched_student.student_id} ({matched_student.full_name}). Each student must have a unique face."
                })

    student.face_image = stored
    student.has_face_data = True
    db.session.commit()
    return jsonify({"ok": True, "message": "Face saved successfully."})


# ============================================================
# FACE: verification at login (strict, single-student LBPH)
# ============================================================
@api_bp.route("/api/face/verify", methods=["POST"])
def face_verify():
    from ai.face_engine import VERIFY_THRESHOLD_LOGIN
    data       = request.get_json(silent=True) or {}
    student_id = (data.get("student_id") or "").strip()
    image      = data.get("image", "")

    if not student_id:
        return jsonify({"ok": False, "error": "Student ID is required."})

    student = Student.query.filter_by(student_id=student_id).first()
    if not student:
        return jsonify({"ok": False, "error": "Student account not found."})

    if not student.face_image or not student.has_face_data:
        return jsonify({"ok": False, "error": "No registered face found for this account."})

    frame = face_engine.frame_from_b64(image)
    if frame is None:
        return jsonify({"ok": False,
                        "error": "Camera connection failed. Please allow webcam permissions."})

    faces = face_engine.detect_faces(frame)
    if len(faces) == 0:
        return jsonify({"ok": False,
                        "error": "Face not visible. Please look directly at the camera."})
    if len(faces) > 1:
        return jsonify({"ok": False,
                        "error": "Multiple faces detected! Only the registered student may be present."})

    # Gaze check at login
    analysis    = face_engine.analyze(image, attempt_id=0)
    head_offset = analysis.get("head_offset", 0)
    if head_offset > 52:
        return jsonify({"ok": False,
                        "error": "Please look directly at the camera. Face is off-center."})

    live_face, err = face_engine.best_face_b64(frame)
    if live_face is None:
        return jsonify({"ok": False,
                        "error": "Could not extract face. Please face the camera clearly."})

    try:
        recognizer            = FaceEngine.build_recognizer([(student.face_image, 0)])
        label, confidence, ok = FaceEngine.verify(
            recognizer, live_face, threshold=VERIFY_THRESHOLD_LOGIN
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": f"Face recognition error: {exc}"})

    if label != 0 or not ok:
        return jsonify({"ok": False,
                        "error": "Face does not match the registered student. "
                                 "Ensure good lighting and face the camera directly.",
                        "confidence": round(float(confidence), 2)})

    session["face_verified_student"] = student.id
    return jsonify({"ok": True, "message": "Face verified successfully!",
                    "student_id": student.student_id,
                    "confidence": round(float(confidence), 2)})


# ============================================================
# FACE: pre-exam identity gate (called from pre_exam page)
# Verifies the LOGGED-IN student's face before allowing exam start.
# ============================================================
@api_bp.route("/api/face/verify_identity", methods=["POST"])
def face_verify_identity():
    """
    Pre-exam face gate.
    The logged-in student submits a live frame; if it doesn't match their
    enrolled face the client blocks the Start Exam button.
    Returns: {ok, verified, message, confidence}
    """
    from ai.face_engine import VERIFY_THRESHOLD_LOGIN
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False, "error": "Not authenticated."}), 401

    if not student.has_face_data:
        # No face enrolled → skip gate (login already verified password)
        return jsonify({"ok": True, "verified": True,
                        "message": "Face registration not completed — skipping gate."})

    data  = request.get_json(silent=True) or {}
    image = data.get("image", "")

    frame = face_engine.frame_from_b64(image)
    if frame is None:
        return jsonify({"ok": False, "verified": False,
                        "error": "Camera error. Please allow webcam access."})

    faces = face_engine.detect_faces(frame)
    if len(faces) == 0:
        return jsonify({"ok": False, "verified": False,
                        "error": "Face not visible. Look straight at the camera."})
    if len(faces) > 1:
        return jsonify({"ok": False, "verified": False,
                        "error": "Multiple people detected. Only you may be present."})

    live_face, _ = face_engine.best_face_b64(frame)
    if not live_face:
        return jsonify({"ok": False, "verified": False,
                        "error": "Could not extract face. Adjust lighting and try again."})

    try:
        recognizer            = FaceEngine.build_recognizer([(student.face_image, 0)])
        label, confidence, ok = FaceEngine.verify(
            recognizer, live_face, threshold=VERIFY_THRESHOLD_LOGIN
        )
    except Exception as exc:
        return jsonify({"ok": False, "verified": False,
                        "error": f"Verification error: {exc}"})

    if label == 0 and ok:
        session["face_verified_student"] = student.id
        return jsonify({"ok": True, "verified": True,
                        "message": f"Identity confirmed. Welcome, {student.full_name}!",
                        "confidence": round(float(confidence), 2)})

    return jsonify({"ok": False, "verified": False,
                    "confidence": round(float(confidence), 2),
                    "error": "Your face does not match the registered student. "
                             "Ensure good lighting and face the camera directly."})


# ============================================================
# EXAM: start attempt -> returns attempt + randomized questions
# ============================================================
@api_bp.route("/api/exam/start", methods=["POST"])
def exam_start():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False, "error": "Not authenticated."}), 401

    # Check if student has face data registered
    if not student.has_face_data:
        return jsonify({"ok": False, "error": "Face registration required. Please complete face registration before taking exams."}), 403

    data = request.get_json(silent=True) or {}
    exam_id = data.get("exam_id")
    exam = Exam.query.get(exam_id)
    if not exam or exam.status != "active":
        return jsonify({"ok": False, "error": "Exam not available."}), 404

    # ── Date window check ──────────────────────────────────────────────────
    from datetime import datetime as _dt
    _now = _dt.utcnow()
    if exam.start_date and _now < exam.start_date:
        opens_str = exam.start_date.strftime("%d %b %Y %H:%M") + " UTC"
        return jsonify({"ok": False, "error": f"This exam has not started yet. It opens on {opens_str}."}), 403
    if exam.end_date and _now > exam.end_date:
        closed_str = exam.end_date.strftime("%d %b %Y %H:%M") + " UTC"
        return jsonify({"ok": False, "error": f"This exam is closed. It ended on {closed_str}."}), 403

    # ── Attempt limit check ───────────────────────────────────────────────
    max_att = exam.max_attempts if exam.max_attempts is not None else 3
    finished_count = ExamAttempt.query.filter(
        ExamAttempt.student_id == student.id,
        ExamAttempt.exam_id == exam.id,
        ExamAttempt.status.in_(["completed", "cancelled"])
    ).count()
    if finished_count >= max_att:
        return jsonify({"ok": False, "error": f"You have used all {max_att} allowed attempt(s) for this exam. No further attempts are permitted."}), 403

    # Check if exam is organization-specific and student belongs to that organization
    if exam.organization_id and student.organization_id != exam.organization_id:
        return jsonify({"ok": False, "error": "This exam is only available to students registered with the organization that created it."}), 403

    # Check if student is shortlisted for this organization's exam
    if exam.organization_id:
        # Check organization-specific shortlist
        shortlist = Shortlist.query.filter(
            (Shortlist.student_id == student.id) | 
            (Shortlist.student_usn == student.student_id),
            Shortlist.organization_id == exam.organization_id
        ).first()
        if shortlist:
            return jsonify({"ok": False, "error": f"You are shortlisted by this organization. Reason: {shortlist.reason}. Contact administrator."}), 403
    else:
        # Check global shortlist (admin-created)
        shortlist = Shortlist.query.filter(
            (Shortlist.student_id == student.id) | 
            (Shortlist.student_usn == student.student_id),
            Shortlist.organization_id == None
        ).first()
        if shortlist:
            return jsonify({"ok": False, "error": f"You are shortlisted. Reason: {shortlist.reason}. Contact administrator."}), 403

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

    # Check if attempt was flagged as cancelled by policy or explicit cancel request
    if data.get("cancel") or attempt.status == "cancelled":
        attempt.status = "cancelled"
        attempt.behaviour_status = "Cancelled"
    else:
        attempt.status = "completed"
        attempt.behaviour_status = "Warning" if attempt.cheating_score >= 35.0 or attempt.warnings >= 4 else "Good"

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
    screenshot = data.get("screenshot", "")  # Capture screenshot on event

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
                  weight=violation["weight"],
                  screenshot=screenshot)  # Store screenshot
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
# PROCTOR: camera frame analysis (OpenCV / MediaPipe) — v2
# Upgraded: strict identity verification, identity-block signal,
#           attempt_id passed to FaceEngine for time-window gaze.
# ============================================================
@api_bp.route("/api/proctor/frame", methods=["POST"])
def proctor_frame():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False}), 401

    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    image      = data.get("image", "")

    attempt = ExamAttempt.query.get(attempt_id)
    if not attempt or attempt.student_id != student.id:
        return jsonify({"ok": False}), 404

    if attempt.status in ("cancelled", "completed"):
        return jsonify({"ok": True, "cancelled": attempt.status == "cancelled",
                        "alerts": [], "identity_blocked": False})

    frame = face_engine.frame_from_b64(image)
    if frame is None:
        return jsonify({"ok": False, "error": "bad frame"})

    # Pass attempt_id so FaceEngine can maintain per-attempt gaze timers
    analysis = face_engine.analyze(image, attempt_id=attempt.id)
    p = Proctor(attempt)

    # ── Strict identity verification ─────────────────────────────────────
    # Build a recogniser from ONLY this student's enrolled face (label 0).
    # Compare every live frame face against label 0.
    # face_ok=True  → matches the enrolled student → no identity issue
    # face_ok=False → face present but doesn't match → potential impersonation
    face_ok = True
    if student.has_face_data:
        try:
            from ai.face_engine import FaceEngine as _FE, VERIFY_THRESHOLD_PROCTOR
            samples    = [(student.face_image, 0)]
            recognizer = _FE.build_recognizer(samples)
            live, err  = face_engine.best_face_b64(frame)
            if live:
                label, conf, ok = _FE.verify(
                    recognizer, live, threshold=VERIFY_THRESHOLD_PROCTOR
                )
                # Accept only if the best matching face is label 0 (this student)
                face_ok = (label == 0 and ok)
            # If no face extracted from live frame, do NOT flag mismatch —
            # face_missing violation handles the "no face" case separately.
        except Exception:
            face_ok = True   # verification error → give benefit of the doubt

    violations = p.evaluate_frame(analysis, face_ok=face_ok)

    # ── Object detection violations ───────────────────────────────────────
    objects_detected    = analysis.get("objects_detected", [])
    object_violations   = p.evaluate_objects(objects_detected)
    violations.extend(object_violations)

    alerts           = []
    cancelled        = False
    identity_blocked = p.is_identity_blocked()

    if violations:
        for v in violations:
            vrec = Violation(
                attempt_id     = attempt.id,
                violation_type = v["type"],
                message        = v["message"],
                severity       = v["severity"],
                weight         = v["weight"],
                screenshot     = image,
            )
            db.session.add(vrec)
        attempt.warnings += len(violations)
        db.session.commit()

        final_weights         = [x.weight for x in attempt.violations]
        attempt.cheating_score = Proctor.compute_cheating_score(final_weights)
        db.session.commit()

        att_viol_count = Violation.query.filter_by(attempt_id=attempt.id).count()

        # Determine cancellation (check in severity order)
        for v in violations:
            cancelled, remaining, text = p.apply_event(
                v, att_viol_count - 1, violation_type=v["type"]
            )
            if cancelled:
                break

        # Build client alert list (all violations, not just first)
        for v in violations:
            alerts.append({"severity": v["severity"], "message": v["message"]})

    if cancelled:
        attempt.status           = "cancelled"
        attempt.behaviour_status = "Cancelled"
        db.session.commit()

    return jsonify({
        "ok":               True,
        "cancelled":        cancelled,
        "alerts":           alerts,
        "face_count":       analysis.get("face_count", 0),
        "gaze_ok":          analysis.get("gaze_ok", True),
        "head_offset":      analysis.get("head_offset", 0),
        "objects_detected": objects_detected,
        "face_verified":    face_ok,
        "identity_blocked": identity_blocked,  # client shows ID-error overlay when True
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
# VOICE WARNING — reported by browser-side Web Audio detector
# Warning-only. Exam is NEVER cancelled for voice.
# ============================================================
import time as _time
_voice_warn_cooldown = {}   # attempt_id -> last_warn_epoch

@api_bp.route("/api/proctor/voice_warn", methods=["POST"])
def proctor_voice_warn():
    student = _student_from_session()
    if not student:
        return jsonify({"ok": False}), 401

    data = request.get_json(silent=True) or {}
    attempt_id = data.get("attempt_id")
    attempt = ExamAttempt.query.get(attempt_id)
    if not attempt or attempt.student_id != student.id:
        return jsonify({"ok": False}), 404

    if attempt.status != "in_progress":
        return jsonify({"ok": True, "skipped": True})

    # Per-attempt cooldown: log at most once every 15 seconds
    now = _time.time()
    last = _voice_warn_cooldown.get(attempt_id, 0)
    if now - last < 15:
        return jsonify({"ok": True, "cooldown": True})
    _voice_warn_cooldown[attempt_id] = now

    v = Violation(
        attempt_id=attempt.id,
        violation_type="voice_detected",
        message="Voice detected. Please stay silent during the exam.",
        severity="warning",
        weight=1.5,   # low weight — warning only, never triggers cancellation
    )
    db.session.add(v)
    attempt.warnings += 1
    db.session.commit()
    return jsonify({"ok": True, "warned": True})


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