# ============================================================
# AI Proctor
# Applies a set of rules to a chunk of analysis results and
# converts them into violations with severity + weight for the
# cheating-score calculation. The 3-warning cancellation policy
# is enforced here.
# ============================================================
from config import Config

# Violation weights for the cheating score (0-100 scale) - reduced to be less punitive
WEIGHTS = {
    "face_missing": 2.0,
    "multiple_faces": 4.0,
    "identity_mismatch": 5.0,
    "eye_gaze": 1.0,
    "head_movement": 1.0,
    "voice_detected": 2.0,
    "tab_switch": 2.0,
    "fullscreen_exit": 2.0,
    "browser_minimize": 2.0,
    "object_detected": 2.0,
    "phone_detected": 3.0,
    "book_detected": 2.0,
}

MESSAGES = {
    "face_missing": "Face not detected. Please look at the camera.",
    "multiple_faces": "Multiple faces detected. Only one student is allowed.",
    "identity_mismatch": "Face verification failed. Please keep your face in the frame.",
    "eye_gaze": "Please keep your eyes on the screen.",
    "head_movement": "Keep your head steady and facing the screen.",
    "voice_detected": "Voice detected. Talking is not allowed during the exam.",
    "tab_switch": "Tab switching detected. Return to the exam.",
    "fullscreen_exit": "Fullscreen mode exited. Please return to fullscreen.",
    "browser_minimize": "Browser minimized. This activity has been recorded.",
    "object_detected": "Suspicious object detected. Please remove any unauthorized items.",
    "phone_detected": "Phone detected! This is strictly prohibited during the exam.",
    "book_detected": "Book or notes detected. Please remove them.",
}


import time

# In-memory debounce state dictionary keyed by attempt_id
_ATTEMPT_TRACKERS = {}

def get_tracker(attempt_id):
    now = time.time()
    # Periodic cleanup of stale attempts older than 2 hours
    if len(_ATTEMPT_TRACKERS) > 50:
        expired = [aid for aid, t in _ATTEMPT_TRACKERS.items() if now - t.get("last_seen", now) > 7200]
        for aid in expired:
            _ATTEMPT_TRACKERS.pop(aid, None)

    if attempt_id not in _ATTEMPT_TRACKERS:
        _ATTEMPT_TRACKERS[attempt_id] = {
            "face_missing_streak": 0,
            "multiple_faces_streak": 0,
            "gaze_bad_streak": 0,
            "head_movement_streak": 0,
            "phone_streak": 0,
            "book_streak": 0,
            "identity_bad_streak": 0,
            "last_seen": now,
        }
    _ATTEMPT_TRACKERS[attempt_id]["last_seen"] = now
    return _ATTEMPT_TRACKERS[attempt_id]


class Proctor:
    def __init__(self, attempt, exam_engine=None):
        self.attempt = attempt
        self.max_warnings = Config.MAX_WARNINGS
        self.max_tab_switches = getattr(Config, "MAX_TAB_SWITCHES", 2)
        self.max_phone_detections = getattr(Config, "MAX_PHONE_DETECTIONS", 2)
        self.max_gaze_violations = getattr(Config, "MAX_GAZE_VIOLATIONS", 5)
        self.max_minimize_limit = getattr(Config, "MAX_MINIMIZE_LIMIT", 2)

    # ---- evaluate a camera frame ----

    def evaluate_frame(self, analysis, face_ok=True):
        """
        analysis: dict from FaceEngine.analyze()
        Returns a list of violations dicts (empty if compliant).
        Uses stateful consecutive-frame debouncing so single blinks, momentary
        movements, and lighting glitches do NOT generate false violations.
        """
        violations = []
        attempt_id = getattr(self.attempt, "id", 0)
        tracker = get_tracker(attempt_id)

        if not analysis.get("available", False):
            tracker["face_missing_streak"] += 1
            if tracker["face_missing_streak"] >= 3:
                violations.append(self._build("face_missing"))
                tracker["face_missing_streak"] = 0
            return violations

        count = analysis.get("face_count", 0)

        # 1. Multiple faces:
        # Require 2 consecutive frames to avoid background/poster flickers
        if count > 1:
            tracker["multiple_faces_streak"] += 1
            if tracker["multiple_faces_streak"] >= 2:
                violations.append(self._build("multiple_faces"))
                tracker["multiple_faces_streak"] = 0
        else:
            tracker["multiple_faces_streak"] = 0

        # 2. Face missing:
        # Require 3 consecutive frames (~3.6s) to avoid false alarms from blinks or looking down at keys
        if count == 0:
            tracker["face_missing_streak"] += 1
            if tracker["face_missing_streak"] >= 3:
                violations.append(self._build("face_missing"))
                tracker["face_missing_streak"] = 0
        else:
            tracker["face_missing_streak"] = 0

        # 3. Identity (face recognition) check:
        # Require 5 consecutive mismatches to avoid lighting/angle flickers
        if face_ok is False and count >= 1:
            tracker["identity_bad_streak"] += 1
            if tracker["identity_bad_streak"] >= 5:
                violations.append(self._build("identity_mismatch"))
                tracker["identity_bad_streak"] = 0
        else:
            tracker["identity_bad_streak"] = 0

        # 4. Eye gaze:
        # Only fire after 4 consecutive frames of bad gaze (~4.8s)
        if count >= 1:
            if not analysis.get("gaze_ok", True):
                tracker["gaze_bad_streak"] += 1
                if tracker["gaze_bad_streak"] >= 4:
                    violations.append(self._build("eye_gaze"))
                    tracker["gaze_bad_streak"] = 0
            else:
                tracker["gaze_bad_streak"] = 0

        # 5. Head movement:
        # Face significantly displaced from center (> 55%) for 3 consecutive frames
        offset = analysis.get("head_offset", 0)
        if count >= 1 and offset > 55:
            tracker["head_movement_streak"] += 1
            if tracker["head_movement_streak"] >= 3:
                violations.append(self._build("head_movement"))
                tracker["head_movement_streak"] = 0
        else:
            tracker["head_movement_streak"] = 0

        return violations

    def _build(self, vtype):
        return {
            "type": vtype,
            "message": MESSAGES.get(vtype, vtype),
            "severity": "critical" if vtype in ("multiple_faces", "identity_mismatch", "phone_detected") else "warning",
            "weight": WEIGHTS.get(vtype, 1.0),
        }

    def evaluate_objects(self, objects):
        """
        Evaluate detected objects with multi-frame persistence to eliminate false positives.
        Objects must persist across 2 consecutive frames (~2.4s) to trigger a violation.
        """
        violations = []
        attempt_id = getattr(self.attempt, "id", 0)
        tracker = get_tracker(attempt_id)

        detected_types = {obj.get("type", "object") for obj in objects}

        # Mobile Phone Persistence:
        # Require 3 consecutive frames (~3.6s) to avoid transient reflections / background objects
        if "phone" in detected_types:
            tracker["phone_streak"] += 1
            if tracker["phone_streak"] >= 3:
                violations.append(self._build("phone_detected"))
                tracker["phone_streak"] = 0
        else:
            tracker["phone_streak"] = 0

        # Books / Study Material Persistence:
        if "book" in detected_types:
            tracker["book_streak"] += 1
            if tracker["book_streak"] >= 3:
                violations.append(self._build("book_detected"))
                tracker["book_streak"] = 0
        else:
            tracker["book_streak"] = 0

        return violations

    # ---- cheating score ----
    @staticmethod
    def compute_cheating_score(violations_weights):
        """Weighted sum of violation weights clipped to 0-100."""
        total = sum(violations_weights)
        return round(min(100.0, total * 10), 1)

    # ---- violation type-based cancellation policy ----
    def apply_event(self, violation, current_warnings, violation_type=None):
        """
        Applies a violation event. Returns (cancelled, warnings_remaining, status_text).
        current_warnings is the count of violations so far for this attempt.
        violation_type is the specific type of violation for type-based limits.
        """
        if violation_type is None and isinstance(violation, dict):
            violation_type = violation.get("type")

        # 1. Looking away / voice: Warn only, NEVER cancel exam!
        if violation_type in ("eye_gaze", "head_movement", "voice_detected"):
            return False, 999, "Warning: Please stay focused and silent during the exam!"

        # 2. Phone detection: Strictly 2 attempts limit
        elif violation_type == "phone_detected":
            phone_count = self._count_violations_by_type("phone_detected")
            if phone_count >= 2:
                return True, 0, "Exam Cancelled - Mobile phone detected 2 times (limit: 2)"
            remaining = 2 - phone_count
            return False, remaining, f"Warning: Phone detected! {remaining} more attempt will cancel your exam."

        # 3. Screen Minimize / Tab Switch / Fullscreen exit: Strictly 2 attempts limit
        elif violation_type in ("browser_minimize", "tab_switch", "fullscreen_exit"):
            # Count total minimize/tab switch events for this attempt
            from models import Violation
            minimize_count = Violation.query.filter(
                Violation.attempt_id == self.attempt.id,
                Violation.violation_type.in_(["browser_minimize", "tab_switch", "fullscreen_exit"])
            ).count()

            if minimize_count >= 2:
                return True, 0, "Exam Cancelled - Screen minimized / tab switched 2 times (limit: 2)"
            remaining = 2 - minimize_count
            return False, remaining, f"Warning: Screen minimized or tab switched. {remaining} more attempt will cancel your exam."

        # 4. Other violations (e.g. multiple faces, identity mismatch): Use general warning limit
        if (current_warnings + 1) >= self.max_warnings:
            return True, 0, "Exam Cancelled - Multiple violations detected"
        remaining = self.max_warnings - (current_warnings + 1)
        return False, remaining, f"Warning: Suspicious activity detected ({violation_type})."
    
    def _count_violations_by_type(self, violation_type):
        """Count violations of a specific type for this attempt."""
        from models import Violation
        return Violation.query.filter_by(
            attempt_id=self.attempt.id,
            violation_type=violation_type
        ).count()