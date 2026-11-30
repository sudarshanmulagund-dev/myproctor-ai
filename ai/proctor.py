# ============================================================
# AI Proctor  — v2  (Smart Cheat Detection)
# ─────────────────────────────────────────────────────────
# Upgrade highlights (Nov 2026):
#   • Identity mismatch: 6 consecutive bad frames → violation.
#     Pauses exam + shows identity error overlay on client.
#   • Multiple faces: 3 consecutive frames required → alert.
#   • Eye gaze: driven by time-window in FaceEngine; proctor
#     only checks the final gaze_ok flag (no extra streak here).
#   • Object detection: requires 4 consecutive frames for phone,
#     5 for book (book outlines have more natural false-positives).
#   • Each violation type has an independent streak counter so
#     different events don't interfere with each other.
#   • Cheating score uses weighted sum scaled to 0-100.
#   • Cancellation policy is type-specific (see apply_event).
# ============================================================
import time
from config import Config

# ── Violation weights ──────────────────────────────────────────────────────
# Weights feed into compute_cheating_score (sum × 10, capped at 100).
WEIGHTS = {
    "face_missing":       2.0,
    "multiple_faces":     5.0,   # raised — serious violation
    "identity_mismatch":  6.0,   # raised — exam integrity breach
    "eye_gaze":           1.0,
    "head_movement":      0.8,
    "voice_detected":     1.5,
    "tab_switch":         2.5,
    "fullscreen_exit":    2.0,
    "browser_minimize":   2.0,
    "object_detected":    2.0,
    "phone_detected":     4.0,   # raised — strict hardware policy
    "book_detected":      2.5,
}

MESSAGES = {
    "face_missing":       "⚠ Face not visible. Please look directly at the camera.",
    "multiple_faces":     "🚨 Multiple persons detected! Only the registered student may be present.",
    "identity_mismatch":  "🔴 Identity verification failed. Your face does not match the registered student.",
    "eye_gaze":           "👁 You have been looking away from the screen for too long. Please focus.",
    "head_movement":      "Head turned too far. Please face the screen.",
    "voice_detected":     "🎤 Voice detected. Please stay silent during the exam.",
    "tab_switch":         "🔄 Tab switching detected. Return to the exam immediately.",
    "fullscreen_exit":    "⛶ Fullscreen exited. Please return to fullscreen mode.",
    "browser_minimize":   "⬇ Browser minimized. This action has been recorded.",
    "object_detected":    "⚠ Suspicious object detected. Remove all unauthorized items.",
    "phone_detected":     "📱 Mobile phone detected! This is strictly prohibited.",
    "book_detected":      "📖 Book or notes detected. Remove all study materials.",
}

SEVERITY = {
    "multiple_faces":    "critical",
    "identity_mismatch": "critical",
    "phone_detected":    "critical",
}

# ── In-memory per-attempt state ───────────────────────────────────────────
_ATTEMPT_TRACKERS: dict = {}


def get_tracker(attempt_id: int) -> dict:
    now = time.time()
    # Expire trackers older than 2 hours to prevent memory leaks
    if len(_ATTEMPT_TRACKERS) > 60:
        expired = [
            aid for aid, t in _ATTEMPT_TRACKERS.items()
            if now - t.get("last_seen", now) > 7200
        ]
        for aid in expired:
            _ATTEMPT_TRACKERS.pop(aid, None)

    if attempt_id not in _ATTEMPT_TRACKERS:
        _ATTEMPT_TRACKERS[attempt_id] = {
            # consecutive-frame counters (reset on clean frame)
            "face_missing_streak":      0,
            "multiple_faces_streak":    0,
            "gaze_bad_streak":          0,
            "head_movement_streak":     0,
            "identity_bad_streak":      0,
            "phone_streak":             0,
            "book_streak":              0,
            # timestamp tracking
            "last_seen":                now,
            # identity block state: once triggered, stays until face confirmed
            "identity_blocked":         False,
            "identity_blocked_since":   0.0,
        }
    _ATTEMPT_TRACKERS[attempt_id]["last_seen"] = now
    return _ATTEMPT_TRACKERS[attempt_id]


def reset_tracker(attempt_id: int) -> None:
    """Remove tracker for a completed or cancelled attempt."""
    _ATTEMPT_TRACKERS.pop(attempt_id, None)


class Proctor:
    # ── Required consecutive-frame counts before firing each violation ────
    STREAK_FACE_MISSING    = 4   # ~4-5 s at 1 frame/s
    STREAK_MULTIPLE_FACES  = 3   # ~3 s — genuine second person
    STREAK_IDENTITY_BAD    = 6   # ~6 s — allow angle/lighting variation
    STREAK_GAZE_BAD        = 1   # FaceEngine already applies time-window
    STREAK_HEAD_MOVEMENT   = 4   # ~4 s
    STREAK_PHONE           = 4   # ~4 s — reduces background false-positives
    STREAK_BOOK            = 5   # ~5 s — book shapes have higher FP rate

    def __init__(self, attempt, exam_engine=None):
        self.attempt            = attempt
        self.max_warnings       = Config.MAX_WARNINGS
        self.max_tab_switches   = getattr(Config, "MAX_TAB_SWITCHES",   3)
        self.max_phone          = getattr(Config, "MAX_PHONE_DETECTIONS", 3)
        self.max_gaze           = getattr(Config, "MAX_GAZE_VIOLATIONS",  10)
        self.max_minimize       = getattr(Config, "MAX_MINIMIZE_LIMIT",   3)

    # ── Build a violation dict ─────────────────────────────────────────────
    def _build(self, vtype: str) -> dict:
        return {
            "type":     vtype,
            "message":  MESSAGES.get(vtype, vtype),
            "severity": SEVERITY.get(vtype, "warning"),
            "weight":   WEIGHTS.get(vtype, 1.0),
        }

    # ── Camera-frame evaluation ────────────────────────────────────────────
    def evaluate_frame(self, analysis: dict, face_ok: bool = True) -> list:
        """
        Evaluate one camera frame analysis dict (from FaceEngine.analyze).
        Returns a list of violation dicts.

        face_ok:  True if the enrolled student's face was recognised in this
                  frame; False means someone else or unrecognisable face.
        """
        violations = []
        attempt_id = getattr(self.attempt, "id", 0)
        tracker    = get_tracker(attempt_id)

        # ── Frame unavailable / camera error ─────────────────────────────
        if not analysis.get("available", False):
            tracker["face_missing_streak"] += 1
            if tracker["face_missing_streak"] >= self.STREAK_FACE_MISSING:
                violations.append(self._build("face_missing"))
                tracker["face_missing_streak"] = 0
            return violations

        count  = analysis.get("face_count", 0)
        offset = analysis.get("head_offset", 0)

        # 1. MULTIPLE FACES ─────────────────────────────────────────────
        if count > 1:
            tracker["multiple_faces_streak"] += 1
            if tracker["multiple_faces_streak"] >= self.STREAK_MULTIPLE_FACES:
                violations.append(self._build("multiple_faces"))
                tracker["multiple_faces_streak"] = 0
        else:
            tracker["multiple_faces_streak"] = 0

        # 2. FACE MISSING ───────────────────────────────────────────────
        if count == 0:
            tracker["face_missing_streak"] += 1
            if tracker["face_missing_streak"] >= self.STREAK_FACE_MISSING:
                violations.append(self._build("face_missing"))
                tracker["face_missing_streak"] = 0
        else:
            tracker["face_missing_streak"] = 0

        # 3. IDENTITY MISMATCH (strict face verification) ───────────────
        # Only checked when face is visible (count >= 1).
        # Requires STREAK_IDENTITY_BAD consecutive bad frames to fire.
        # Once fired, the exam is paused client-side until cleared.
        if face_ok is False and count >= 1:
            tracker["identity_bad_streak"] += 1
            if tracker["identity_bad_streak"] >= self.STREAK_IDENTITY_BAD:
                violations.append(self._build("identity_mismatch"))
                tracker["identity_bad_streak"] = 0
                tracker["identity_blocked"]      = True
                tracker["identity_blocked_since"] = time.time()
        else:
            # Face recognised → clear the block
            tracker["identity_bad_streak"] = 0
            tracker["identity_blocked"]     = False

        # 4. EYE GAZE (time-window already applied in FaceEngine) ───────
        if count >= 1 and not analysis.get("gaze_ok", True):
            tracker["gaze_bad_streak"] += 1
            if tracker["gaze_bad_streak"] >= self.STREAK_GAZE_BAD:
                violations.append(self._build("eye_gaze"))
                tracker["gaze_bad_streak"] = 0
        else:
            tracker["gaze_bad_streak"] = 0

        # 5. HEAD MOVEMENT ──────────────────────────────────────────────
        # Fires when face is significantly off-centre for sustained period
        if count >= 1 and offset > 55:
            tracker["head_movement_streak"] += 1
            if tracker["head_movement_streak"] >= self.STREAK_HEAD_MOVEMENT:
                violations.append(self._build("head_movement"))
                tracker["head_movement_streak"] = 0
        else:
            tracker["head_movement_streak"] = 0

        return violations

    # ── Object-detection evaluation ────────────────────────────────────────
    def evaluate_objects(self, objects: list) -> list:
        """
        Evaluate objects detected by FaceEngine.detect_objects.
        Requires sustained consecutive-frame detection before firing a
        violation to eliminate transient reflections / background items.
        """
        violations  = []
        attempt_id  = getattr(self.attempt, "id", 0)
        tracker     = get_tracker(attempt_id)
        types       = {o.get("type", "") for o in objects}

        # Phone
        if "phone" in types:
            tracker["phone_streak"] += 1
            if tracker["phone_streak"] >= self.STREAK_PHONE:
                violations.append(self._build("phone_detected"))
                tracker["phone_streak"] = 0
        else:
            tracker["phone_streak"] = 0

        # Book / notes
        if "book" in types:
            tracker["book_streak"] += 1
            if tracker["book_streak"] >= self.STREAK_BOOK:
                violations.append(self._build("book_detected"))
                tracker["book_streak"] = 0
        else:
            tracker["book_streak"] = 0

        return violations

    # ── Identity block state query ─────────────────────────────────────────
    def is_identity_blocked(self) -> bool:
        """True if the last identity check resulted in a block state."""
        attempt_id = getattr(self.attempt, "id", 0)
        tracker    = get_tracker(attempt_id)
        return tracker.get("identity_blocked", False)

    # ── Cheating score ─────────────────────────────────────────────────────
    @staticmethod
    def compute_cheating_score(violations_weights: list) -> float:
        """Weighted sum of violation weights, scaled to 0–100."""
        total = sum(violations_weights)
        return round(min(100.0, total * 10), 1)

    # ── Cancellation / warning policy ─────────────────────────────────────
    def apply_event(self, violation: dict, current_warnings: int,
                    violation_type: str = None):
        """
        Apply a violation event and decide whether to cancel the exam.
        Returns (cancelled: bool, warnings_remaining: int, status_text: str).

        Type-specific limits:
          eye_gaze / head_movement / voice_detected → warning only, never cancel
          phone_detected                             → cancel after MAX_PHONE
          tab_switch / fullscreen_exit / minimize    → cancel after MAX_MINIMIZE
          identity_mismatch                          → pause exam (client blocks UI)
          multiple_faces                             → warning, counts toward MAX_WARNINGS
          face_missing                               → warning only
        """
        if violation_type is None and isinstance(violation, dict):
            violation_type = violation.get("type")

        # ── Soft warnings: never cancel ────────────────────────────────
        if violation_type in ("eye_gaze", "head_movement", "voice_detected", "face_missing"):
            return False, 999, "Warning: Please stay focused and silent during the exam."

        # ── Phone detection ────────────────────────────────────────────
        if violation_type == "phone_detected":
            phone_count = self._count_violations_by_type("phone_detected")
            if phone_count >= self.max_phone:
                return (True, 0,
                        f"Exam Cancelled — Mobile phone detected {self.max_phone} times.")
            remaining = self.max_phone - phone_count
            return (False, remaining,
                    f"⚠ Phone detected! {remaining} more detection(s) will cancel your exam.")

        # ── Browser minimize / tab switch / fullscreen ─────────────────
        if violation_type in ("browser_minimize", "tab_switch", "fullscreen_exit"):
            from models import Violation
            nav_count = Violation.query.filter(
                Violation.attempt_id == self.attempt.id,
                Violation.violation_type.in_(
                    ["browser_minimize", "tab_switch", "fullscreen_exit"]
                )
            ).count()
            if nav_count >= self.max_minimize:
                return (True, 0,
                        f"Exam Cancelled — Tab/window switching detected {self.max_minimize} times.")
            remaining = self.max_minimize - nav_count
            return (False, remaining,
                    f"⚠ Tab switch / minimize detected. {remaining} more will cancel your exam.")

        # ── Identity mismatch: pause exam (client shows ID error overlay) ─
        if violation_type == "identity_mismatch":
            # Count previous identity mismatches
            id_count = self._count_violations_by_type("identity_mismatch")
            if id_count >= 3:
                # Three confirmed identity mismatches → cancel
                return (True, 0,
                        "Exam Cancelled — Repeated identity verification failures.")
            remaining = 3 - id_count
            return (False, remaining,
                    f"🔴 Identity mismatch confirmed. {remaining} more will cancel your exam.")

        # ── Multiple faces ─────────────────────────────────────────────
        if violation_type == "multiple_faces":
            mf_count = self._count_violations_by_type("multiple_faces")
            if mf_count >= 3:
                return (True, 0,
                        "Exam Cancelled — Multiple persons detected repeatedly.")
            remaining = 3 - mf_count
            return (False, remaining,
                    f"🚨 Another person detected! {remaining} more detection(s) will cancel your exam.")

        # ── Generic fallback (book, object, etc.) ─────────────────────
        total = current_warnings + 1
        if total >= self.max_warnings:
            return True, 0, "Exam Cancelled — Too many suspicious activities detected."
        remaining = self.max_warnings - total
        return (False, remaining,
                f"⚠ Suspicious activity recorded ({violation_type}). {remaining} more allowed.")

    # ── Helper ─────────────────────────────────────────────────────────────
    def _count_violations_by_type(self, vtype: str) -> int:
        from models import Violation
        return Violation.query.filter_by(
            attempt_id=self.attempt.id,
            violation_type=vtype
        ).count()
