# ============================================================
# Face Engine  — v2  (Smart AI Proctoring)
# ─────────────────────────────────────────────────────────
# Key upgrades (Nov 2026):
#   • Strict face verification: only the enrolled student
#     (label 0) is accepted; confidence LOWER = better match.
#   • Better multiple-face detection: secondary face must be
#     > 30 % of the primary area and > 60 px square.
#   • Eye-gaze: continuous-look-away window (seconds), not
#     per-frame. Single blinks / brief glances are ignored.
#   • Object detection: confidence thresholds + contour size
#     filters.  Face/torso region is masked before scanning.
#   • CLAHE preprocessing for lighting robustness.
#   • MediaPipe gaze (when available) replaces Haar eyes.
# ============================================================
import base64
import math
import os
import time

import cv2
import numpy as np

# ---- cascade paths -------------------------------------------------------
_LOCAL_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _cascade_path(name):
    local = os.path.join(_LOCAL_DATA, name)
    if os.path.exists(local):
        return local
    return os.path.join(cv2.data.haarcascades, name)


FACE_CASCADE    = _cascade_path("haarcascade_frontalface_default.xml")
EYE_CASCADE     = _cascade_path("haarcascade_eye_tree_eyeglasses.xml")
PROFILE_CASCADE = _cascade_path("haarcascade_profileface.xml")

# ── LBPH verification thresholds ──────────────────────────────────────────
# Lower confidence = better match in LBPH (confidence IS the distance).
# Single-sample webcam LBPH routinely yields 50–80 across sessions/lighting.
VERIFY_THRESHOLD_LOGIN   = 85.0   # face login / pre-exam gate
VERIFY_THRESHOLD_PROCTOR = 92.0   # during exam: slightly relaxed


class FaceEngine:
    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------
    def __init__(self):
        self.face_cascade    = cv2.CascadeClassifier(FACE_CASCADE)
        self.eye_cascade     = cv2.CascadeClassifier(EYE_CASCADE)
        self.profile_cascade = cv2.CascadeClassifier(PROFILE_CASCADE)

        # Per-instance gaze timing: maps attempt_id -> timestamp when gaze
        # first went bad.  When gaze recovers, the timer resets.
        self._gaze_bad_since: dict[int, float] = {}
        # Configurable look-away duration before firing a violation (seconds)
        try:
            from config import Config
            self.GAZE_AWAY_SECONDS = float(getattr(Config, "GAZE_AWAY_SECONDS", 4.0))
        except Exception:
            self.GAZE_AWAY_SECONDS = 4.0

        # Lazily load MediaPipe FaceMesh (better gaze landmarks)
        self._mp_face_mesh = None
        self._mediapipe_available = False
        try:
            import mediapipe as mp
            self._mp_face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=False, max_num_faces=4,
                refine_landmarks=True, min_detection_confidence=0.55,
                min_tracking_confidence=0.55,
            )
            self._mediapipe_available = True
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Frame decoding / encoding
    # ------------------------------------------------------------------
    @staticmethod
    def frame_from_b64(b64: str):
        """Decode a base64 data-URL (or raw base64) to a BGR OpenCV frame."""
        if not b64:
            return None
        if "," in b64:
            b64 = b64.split(",", 1)[1]
        try:
            raw = base64.b64decode(b64)
            arr = np.frombuffer(raw, np.uint8)
            return cv2.imdecode(arr, cv2.IMREAD_COLOR)
        except Exception:
            return None

    @staticmethod
    def b64_from_frame(frame) -> str:
        ok, buf = cv2.imencode(".jpg", frame)
        if not ok:
            return ""
        return base64.b64encode(buf).decode("ascii")

    # ------------------------------------------------------------------
    # Face detection
    # ------------------------------------------------------------------
    def detect_faces(self, frame):
        """Detect faces; returns list of (x,y,w,h) sorted largest first."""
        if frame is None:
            return []
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(55, 55)
        )
        # Fall back to profile cascade when frontal misses
        if len(faces) == 0:
            profiles = self.profile_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=6, minSize=(55, 55)
            )
            if len(profiles) > 0:
                faces = profiles

        face_list = [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]
        face_list.sort(key=lambda r: r[2] * r[3], reverse=True)
        return self._filter_significant_faces(face_list)

    def _filter_significant_faces(self, faces):
        """
        Remove spurious tiny detections that cause false multiple-face alerts.
        Secondary face must be ≥ 30 % of the primary area AND ≥ 60 px each side.
        """
        if len(faces) <= 1:
            return faces
        primary_area = faces[0][2] * faces[0][3]
        valid = [faces[0]]
        for f in faces[1:]:
            area = f[2] * f[3]
            if area >= primary_area * 0.30 and f[2] >= 60 and f[3] >= 60:
                valid.append(f)
        return valid

    # ------------------------------------------------------------------
    # Gaze / eye tracking
    # ------------------------------------------------------------------
    def _gaze_ok_mediapipe(self, frame, attempt_id: int = 0) -> bool:
        """
        MediaPipe-based gaze: compare left/right iris X-position relative to
        eye-corner landmarks.  Returns True if the student is looking at screen.
        """
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self._mp_face_mesh.process(rgb)
        if not results.multi_face_landmarks:
            return True  # no face — handled by face_missing logic

        lm = results.multi_face_landmarks[0].landmark
        h, w = frame.shape[:2]

        def px(idx):
            return lm[idx].x * w, lm[idx].y * h

        # Iris centers (MediaPipe refined landmarks)
        # Left eye: iris center ~ 468, corners ~ 33 (inner) / 133 (outer)
        # Right eye: iris center ~ 473, corners ~ 362 (inner) / 263 (outer)
        try:
            lx, _  = px(468)   # left iris X
            rx, _  = px(473)   # right iris X
            ll, _  = px(33)    # left-eye inner corner
            lr, _  = px(133)   # left-eye outer corner
            rl, _  = px(362)   # right-eye inner corner
            rr, _  = px(263)   # right-eye outer corner
        except IndexError:
            return True

        def norm_pos(iris_x, corner_l, corner_r):
            span = abs(corner_r - corner_l)
            if span < 1:
                return 0.5
            return (iris_x - min(corner_l, corner_r)) / span

        lp = norm_pos(lx, ll, lr)
        rp = norm_pos(rx, rl, rr)
        avg = (lp + rp) / 2.0

        # 0 = far left, 1 = far right, 0.5 = centre
        # Accept 0.25 – 0.75 as "looking at screen"
        looking_ok = 0.20 <= avg <= 0.80
        return looking_ok

    def detect_eyes(self, frame, faces):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        eyes = []
        for (x, y, w, h) in faces:
            roi = gray[y:y + h, x:x + w]
            found = self.eye_cascade.detectMultiScale(
                roi, scaleFactor=1.05, minNeighbors=3, minSize=(15, 15)
            )
            for (ex, ey, ew, eh) in found:
                eyes.append((x + ex, y + ey, ew, eh))
        return eyes

    def face_center_offset(self, frame_shape, faces) -> float:
        """
        Returns horizontal deviation of the primary face from screen centre (0–100 %).
        Vertical deviation is intentionally de-weighted to tolerate natural sit-height.
        """
        if not faces:
            return 100.0
        x, y, w, h = faces[0]
        cx = x + w / 2.0
        cy = y + h / 2.0
        fc_x = frame_shape[1] / 2.0
        fc_y = frame_shape[0] / 2.0
        horiz_dev = (abs(cx - fc_x) / fc_x) * 100.0
        vert_raw  = abs(cy - fc_y) / fc_y
        vert_dev  = max(0.0, (vert_raw - 0.20) / 0.80) * 100.0
        combined  = 0.85 * horiz_dev + 0.15 * vert_dev
        return round(min(100.0, combined), 1)

    # ------------------------------------------------------------------
    # Face cropping / enrolment helpers
    # ------------------------------------------------------------------
    def crop_face(self, frame, rect=None, size=(160, 160), pad_ratio=0.1):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if rect is None:
            faces = self.detect_faces(frame)
            if not faces:
                return None
            rect = max(faces, key=lambda r: r[2] * r[3])
        x, y, w, h = rect
        pad_x = int(w * pad_ratio)
        pad_y = int(h * pad_ratio)
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(frame.shape[1], x + w + pad_x)
        y2 = min(frame.shape[0], y + h + pad_y)
        face = gray[y1:y2, x1:x2]
        return cv2.resize(face, size)

    def best_face_b64(self, frame):
        """Return the largest detected face as a base64 JPEG string."""
        faces = self.detect_faces(frame)
        if not faces:
            return None, "face not found"
        rect = max(faces, key=lambda r: r[2] * r[3])
        face = self.crop_face(frame, rect)
        ok, buf = cv2.imencode(".jpg", face)
        if not ok:
            return None, "encode failed"
        return base64.b64encode(buf).decode("ascii"), None

    # ------------------------------------------------------------------
    # LBPH preprocessing (lighting robustness)
    # ------------------------------------------------------------------
    @staticmethod
    def preprocess_face_image(img):
        """CLAHE + resize for lighting-invariant LBPH matching."""
        if img is None:
            return None
        if len(img.shape) == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        img = cv2.resize(img, (160, 160))
        # Equalise locally for varying room lighting
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        return clahe.apply(img)

    # ------------------------------------------------------------------
    # LBPH recogniser build + verify
    # ------------------------------------------------------------------
    @staticmethod
    def _decode_gray_face(b64_face: str):
        """Decode base64 (raw or data-URL) face image to grayscale ndarray."""
        if not b64_face:
            return None
        if "," in b64_face:
            b64_face = b64_face.split(",", 1)[1]
        try:
            raw = base64.b64decode(b64_face)
            arr = np.frombuffer(raw, np.uint8)
            return cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        except Exception:
            return None

    @staticmethod
    def build_recognizer(samples):
        """
        samples: list of (base64_face_image, label_int)
        Returns a trained LBPH recogniser.
        """
        recognizer = cv2.face.LBPHFaceRecognizer_create(
            radius=1, neighbors=8, grid_x=8, grid_y=8
        )
        images, labels = [], []
        for b64, label in samples:
            img = FaceEngine._decode_gray_face(b64)
            if img is None:
                continue
            processed = FaceEngine.preprocess_face_image(img)
            images.append(processed)
            labels.append(label)
        if not images:
            raise ValueError("no face samples available for training")
        recognizer.train(images, np.array(labels))
        return recognizer

    @staticmethod
    def verify(recognizer, b64_face: str, threshold: float = VERIFY_THRESHOLD_PROCTOR):
        """
        Returns (label, confidence, ok).
        ok=True means the face matches (confidence < threshold).
        LBPH confidence: 0 = perfect match, higher = worse.
        """
        try:
            img = FaceEngine._decode_gray_face(b64_face)
            if img is None:
                return -1, 999.0, False
            processed = FaceEngine.preprocess_face_image(img)
            label, confidence = recognizer.predict(processed)
            ok = confidence < threshold
            return int(label), float(confidence), ok
        except Exception:
            return -1, 999.0, False

    def verify_face_frame(
        self,
        enrolled_b64: str,
        frame,
        threshold: float = VERIFY_THRESHOLD_LOGIN,
        rect=None,
    ):
        """
        Compare a live camera frame against a single student's enrolled face.
        Evaluates both padded (10%) and tight (0%) crops so minor Haar-box
        jitter and legacy tight-crop enrolments do not cause false rejections.
        Returns (label, best_confidence, ok).
        """
        enrolled_img = self._decode_gray_face(enrolled_b64)
        if enrolled_img is None or frame is None:
            return -1, 999.0, False

        if rect is None:
            faces = self.detect_faces(frame)
            if not faces:
                return -1, 999.0, False
            rect = faces[0]  # detect_faces returns largest first

        live_variants = []
        for pad in (0.1, 0.0):
            crop = self.crop_face(frame, rect=rect, pad_ratio=pad)
            if crop is not None:
                live_variants.append(self.preprocess_face_image(crop))
        if not live_variants:
            return -1, 999.0, False

        e_160 = cv2.resize(enrolled_img, (160, 160))
        m = int(160 * 0.085)
        e_tight = cv2.resize(e_160[m:160 - m, m:160 - m], (160, 160))
        enrolled_variants = [
            self.preprocess_face_image(e_160),
            self.preprocess_face_image(e_tight),
        ]

        best_conf = 999.0
        for ev in enrolled_variants:
            rec = cv2.face.LBPHFaceRecognizer_create(
                radius=1, neighbors=8, grid_x=8, grid_y=8
            )
            rec.train([ev], np.array([0]))
            for lv in live_variants:
                _, conf = rec.predict(lv)
                if conf < best_conf:
                    best_conf = float(conf)

        return 0, best_conf, best_conf < threshold

    # ------------------------------------------------------------------
    # Object detection (phone / book / notes)
    # ------------------------------------------------------------------
    def detect_objects(self, frame_b64: str) -> list:
        """
        Detect potential cheating objects.
        Uses multi-signal approach: bright-screen glow + geometric contours.
        Each signal has a minimum confidence threshold.
        False positives from face/torso/shirt regions are masked out.
        Returns list of {type, confidence, bbox} dicts.
        """
        frame = self.frame_from_b64(frame_b64)
        if frame is None:
            return []

        h_frame, w_frame = frame.shape[:2]
        frame_area = h_frame * w_frame
        detected_objects = []

        # Mask: exclude face region + torso below face
        faces = self.detect_faces(frame)
        mask = np.ones((h_frame, w_frame), dtype=np.uint8) * 255
        for (fx, fy, fw, fh) in faces:
            mx = int(fw * 0.35)
            my = int(fh * 0.20)
            x1 = max(0, fx - mx)
            y1 = max(0, fy - my)
            x2 = min(w_frame, fx + fw + mx)
            # Also exclude chest/shirt down to 2.5× face height below face top
            y2_torso = min(h_frame, fy + int(fh * 2.5))
            mask[y1:y2_torso, x1:x2] = 0

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray_m = cv2.bitwise_and(gray, gray, mask=mask)

        # ── Signal 1: Active phone screen (bright rectangular glow) ──────
        # Threshold 220 ensures only genuinely bright/lit screens fire
        _, bright = cv2.threshold(gray_m, 220, 255, cv2.THRESH_BINARY)
        cnts, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        phone_found = False
        for cnt in cnts:
            area = cv2.contourArea(cnt)
            # Phone screen: 1% – 20% of frame area
            if area < frame_area * 0.010 or area > frame_area * 0.20:
                continue
            peri  = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.05 * peri, True)
            if 4 <= len(approx) <= 7:
                x, y, bw, bh = cv2.boundingRect(cnt)
                ar = bw / bh if bh > 0 else 0
                # Portrait phone: 0.40–0.65, Landscape: 1.55–2.30
                if (0.40 <= ar <= 0.65 and bh >= 50 and bw >= 24) or \
                   (1.55 <= ar <= 2.30 and bw >= 50 and bh >= 24):
                    detected_objects.append({
                        "type": "phone",
                        "confidence": 0.90,
                        "bbox": (int(x), int(y), int(bw), int(bh))
                    })
                    phone_found = True
                    break

        # ── Signal 2: Geometric contours (phone body / book / notes) ─────
        blurred = cv2.GaussianBlur(gray_m, (5, 5), 0)
        edges   = cv2.Canny(blurred, 40, 110)
        kernel  = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edges   = cv2.dilate(edges, kernel, iterations=1)
        cnts2, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        book_found = False
        for cnt in cnts2:
            area = cv2.contourArea(cnt)
            if area < frame_area * 0.015 or area > frame_area * 0.38:
                continue
            peri  = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.045 * peri, True)
            if 4 <= len(approx) <= 6:
                x, y, bw, bh = cv2.boundingRect(cnt)
                ar = bw / bh if bh > 0 else 0

                # Phone-shaped rectangle
                if not phone_found:
                    if (0.40 <= ar <= 0.65 and bh >= 55 and bw >= 28) or \
                       (1.55 <= ar <= 2.25 and bw >= 55 and bh >= 28):
                        detected_objects.append({
                            "type": "phone",
                            "confidence": 0.78,
                            "bbox": (int(x), int(y), int(bw), int(bh))
                        })
                        phone_found = True

                # Book / notepad: near-square / slightly wide rectangle,
                # must occupy > 4% of frame and be clearly visible
                elif not book_found and (0.65 <= ar <= 1.55) \
                        and bw >= 70 and bh >= 55 \
                        and area >= frame_area * 0.040:
                    # Additional check: reject if inside the face+torso mask
                    # (sometimes shirt pattern creates false rectangle)
                    roi_mask = mask[y:y + bh, x:x + bw]
                    visible_ratio = cv2.countNonZero(roi_mask) / (bw * bh + 1)
                    if visible_ratio > 0.60:          # > 60 % visible outside face zone
                        detected_objects.append({
                            "type": "book",
                            "confidence": 0.72,
                            "bbox": (int(x), int(y), int(bw), int(bh))
                        })
                        book_found = True

        return detected_objects

    # ------------------------------------------------------------------
    # Frame analyser — central summariser called by the proctor API
    # ------------------------------------------------------------------
    def analyze(self, frame_b64: str, attempt_id: int = 0) -> dict:
        """
        Analyse a single camera frame and return a structured dict.
        Gaze is evaluated over time (GAZE_AWAY_SECONDS window), so a single
        momentary glance does NOT trigger the gaze_bad flag.
        """
        frame = self.frame_from_b64(frame_b64)
        if frame is None:
            return {"available": False, "reason": "bad frame"}

        faces  = self.detect_faces(frame)
        offset = self.face_center_offset(frame.shape, faces)
        objects = self.detect_objects(frame_b64)

        result = {
            "available":        True,
            "face_count":       len(faces),
            "head_offset":      offset,
            "objects_detected": objects,
        }

        if len(faces) >= 1:
            # ── Gaze evaluation (time-windowed) ──────────────────────
            if self._mediapipe_available:
                instant_gaze_ok = self._gaze_ok_mediapipe(frame, attempt_id)
            else:
                # Haar fallback: gaze bad only if head is significantly turned
                turned_far          = offset > 45.0
                eyes                = self.detect_eyes(frame, [faces[0]])
                turned_slight_no_eyes = (len(eyes) == 0) and (offset > 28.0)
                instant_gaze_ok     = not (turned_far or turned_slight_no_eyes)

            now = time.time()
            if instant_gaze_ok:
                # Reset timer — student is looking at screen
                self._gaze_bad_since.pop(attempt_id, None)
                result["gaze_ok"] = True
            else:
                # Start or continue the away-timer
                if attempt_id not in self._gaze_bad_since:
                    self._gaze_bad_since[attempt_id] = now
                elapsed = now - self._gaze_bad_since[attempt_id]
                # Only mark gaze_bad after GAZE_AWAY_SECONDS of continuous looking away
                result["gaze_ok"] = elapsed < self.GAZE_AWAY_SECONDS

            result["eyes_detected"] = len(self.detect_eyes(frame, [faces[0]]))
        else:
            result["gaze_ok"]       = True   # no face → face_missing handles it
            result["eyes_detected"] = 0

        return result
