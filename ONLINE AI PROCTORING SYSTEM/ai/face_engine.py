# ============================================================
# Face Engine
# Face detection, eye-gaze approximation, and face verification
# using OpenCV. LBPH (Local Binary Patterns Histograms) is used
# for face recognition so no heavy ML training is required.
#
# MediaPipe is used lazily when available for richer landmark
# based gaze estimation; otherwise OpenCV Haar cascades run.
# ============================================================
import base64
import math
import os

import cv2
import numpy as np

# OpenCV >= 5 no longer bundles the Haar cascades; look in a local
# folder first, then fall back to cv2.data.haarcascades.
_LOCAL_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _cascade_path(name):
    local = os.path.join(_LOCAL_DATA, name)
    if os.path.exists(local):
        return local
    return os.path.join(cv2.data.haarcascades, name)


FACE_CASCADE = _cascade_path("haarcascade_frontalface_default.xml")
EYE_CASCADE = _cascade_path("haarcascade_eye_tree_eyeglasses.xml")
PROFILE_CASCADE = _cascade_path("haarcascade_profileface.xml")


class FaceEngine:
    def __init__(self):
        self.face_cascade = cv2.CascadeClassifier(FACE_CASCADE)
        self.eye_cascade = cv2.CascadeClassifier(EYE_CASCADE)
        self.profile_cascade = cv2.CascadeClassifier(PROFILE_CASCADE)
        self._mediapipe_face_mesh = None
        self._yolo_model = None  # loaded lazily on first object detection call

        # Lazily try to load MediaPipe for gaze estimation
        try:
            import mediapipe as mp
            self._mp_face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=False, max_num_faces=1,
                refine_landmarks=True, min_detection_confidence=0.5
            )
            self._mediapipe_available = True
        except Exception:
            self._mediapipe_available = False

    def _get_yolo(self):
        """Load YOLOv8n lazily on first call."""
        if self._yolo_model is None:
            try:
                from ultralytics import YOLO
                import os
                # Look for model in project root, then fall back to auto-download
                model_path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "..", "..", "yolov8n.pt"
                )
                model_path = os.path.normpath(model_path)
                if os.path.exists(model_path):
                    self._yolo_model = YOLO(model_path)
                else:
                    self._yolo_model = YOLO("yolov8n.pt")
            except Exception as e:
                print(f"[YOLO] Could not load model: {e}")
                self._yolo_model = False  # Mark as unavailable
        return self._yolo_model if self._yolo_model else None

    # ---------------- Frame decoding ----------------
    @staticmethod
    def frame_from_b64(b64):
        """Decode a base64 data URL (or raw base64) string into a BGR frame."""
        if "," in b64:
            b64 = b64.split(",", 1)[1]
        raw = base64.b64decode(b64)
        arr = np.frombuffer(raw, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return img

    @staticmethod
    def b64_from_frame(frame):
        ok, buf = cv2.imencode(".jpg", frame)
        if not ok:
            return ""
        return base64.b64encode(buf).decode("ascii")

    # ------------------------------------------------------------------
    # Detection
    # ------------------------------------------------------------------
    def detect_faces(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(65, 65)
        )
        if not faces:
            # Fallback to profile cascade when no frontal faces are found
            profiles = self.profile_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=6, minSize=(65, 65))
            if len(profiles) > 0:
                faces = profiles
        
        # Normalize and sort by area descending (primary student face is largest)
        face_list = [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]
        face_list.sort(key=lambda r: r[2] * r[3], reverse=True)
        
        # Filter insignificant noise/shadow boxes for multiple faces
        return self.filter_significant_faces(face_list)

    def filter_significant_faces(self, faces):
        """Filter out tiny background artifacts that falsely trigger multiple_faces."""
        if len(faces) <= 1:
            return faces
        primary_area = faces[0][2] * faces[0][3]
        valid = [faces[0]]
        for f in faces[1:]:
            area = f[2] * f[3]
            # Genuine secondary person must be at least 25% of primary face area & min 55px
            if area >= primary_area * 0.25 and f[2] >= 55 and f[3] >= 55:
                valid.append(f)
        return valid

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

    def face_center_offset(self, frame_shape, faces):
        """
        Calculates head deviation percentage (0-100%).
        Focuses on horizontal turning away, with tolerance for normal camera height angle.
        """
        if not faces:
            return 100.0
        largest = faces[0]  # sorted largest first
        x, y, w, h = largest
        cx = x + w / 2.0
        cy = y + h / 2.0
        fc_x = frame_shape[1] / 2.0
        fc_y = frame_shape[0] / 2.0
        
        # Horizontal deviation away from center line
        horiz_dev = (abs(cx - fc_x) / fc_x) * 100.0
        
        # Vertical deviation (allow natural downward eye/sitting position)
        vert_raw = abs(cy - fc_y) / fc_y
        vert_dev = max(0.0, (vert_raw - 0.20) / 0.80) * 100.0
        
        # Head movement/turning away is primarily horizontal
        combined = 0.85 * horiz_dev + 0.15 * vert_dev
        return round(min(100.0, combined), 1)

    # ------------------------------------------------------------------
    # Face enrolment / cropping
    # ------------------------------------------------------------------
    def crop_face(self, frame, rect=None, size=(160, 160)):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if rect is None:
            faces = self.detect_faces(frame)
            if not faces:
                return None
            rect = max(faces, key=lambda r: r[2] * r[3])
        x, y, w, h = rect
        face = gray[y:y + h, x:x + w]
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
    # Verification using LBPH (face recognition / authentication)
    # ------------------------------------------------------------------
    # Preprocessing for face recognition
    # ------------------------------------------------------------------
    @staticmethod
    def preprocess_face_image(img):
        """Apply CLAHE (Contrast Limited Adaptive Histogram Equalization) for lighting invariance."""
        if img is None:
            return None
        if len(img.shape) == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        img = cv2.resize(img, (160, 160))
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        return clahe.apply(img)

    # ------------------------------------------------------------------
    # Verification using LBPH (face recognition / authentication)
    # ------------------------------------------------------------------
    @staticmethod
    def build_recognizer(samples):
        """samples: list of (base64_face_image, label_int). Returns LBPH recognizer."""
        recognizer = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
        images = []
        labels = []
        for b64, label in samples:
            if not b64:
                continue
            raw = base64.b64decode(b64)
            arr = np.frombuffer(raw, np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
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
    def verify(recognizer, b64_face, threshold=120.0):
        raw = base64.b64decode(b64_face)
        arr = np.frombuffer(raw, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
        if img is None:
            return -1, 999.0, False
        processed = FaceEngine.preprocess_face_image(img)
        label, confidence = recognizer.predict(processed)
        ok = confidence < threshold
        return int(label), float(confidence), ok

    # ------------------------------------------------------------------
    # Object detection using YOLOv8 — detects ONLY what is actually
    # visible on camera. No heuristics, no false positives.
    # COCO class 67 = cell phone, class 73 = book
    # ------------------------------------------------------------------
    # YOLO COCO classes we care about
    _YOLO_TARGETS = {
        67: "phone",   # cell phone
        73: "book",    # book
    }
    _YOLO_CONFIDENCE = 0.45   # minimum confidence to flag an object

    def detect_objects(self, frame_b64):
        """
        Detect cheating objects using YOLOv8.
        Only fires when the object is ACTUALLY visible on camera.
        Returns list of {type, confidence, bbox} dicts.
        """
        model = self._get_yolo()
        if model is None:
            return []  # YOLO unavailable → no detections (safe default)

        frame = self.frame_from_b64(frame_b64)
        if frame is None:
            return []

        detected_objects = []
        try:
            # Run inference (verbose=False suppresses console spam)
            results = model(frame, verbose=False, conf=self._YOLO_CONFIDENCE)
            for result in results:
                if result.boxes is None:
                    continue
                for box in result.boxes:
                    cls_id = int(box.cls[0])
                    if cls_id not in self._YOLO_TARGETS:
                        continue
                    conf = float(box.conf[0])
                    x1, y1, x2, y2 = box.xyxy[0].tolist()
                    detected_objects.append({
                        "type": self._YOLO_TARGETS[cls_id],
                        "confidence": round(conf, 3),
                        "bbox": (int(x1), int(y1), int(x2 - x1), int(y2 - y1)),
                    })
        except Exception as e:
            print(f"[YOLO] Detection error: {e}")

        return detected_objects

    # ------------------------------------------------------------------
    # Frame analysis summariser used by the proctor
    # ------------------------------------------------------------------
    def analyze(self, frame_b64):
        """Return a dict describing the current frame state."""
        frame = self.frame_from_b64(frame_b64)
        if frame is None:
            return {"available": False, "reason": "bad frame"}
        faces = self.detect_faces(frame)
        eyes = self.detect_eyes(frame, faces)
        offset = self.face_center_offset(frame.shape, faces)
        objects = self.detect_objects(frame_b64)

        result = {
            "available": True,
            "face_count": len(faces),
            "eyes_detected": len(eyes),
            "head_offset": offset,
            "objects_detected": objects,
        }

        if len(faces) == 1:
            # Gaze evaluation:
            # A student is looking away only if head is genuinely turned sideways (offset > 45%)
            # OR if eyes are missing AND head is tilted away (offset > 25%).
            # Do NOT flag students whose head is centered looking at the screen!
            turned_far = offset > 45.0
            turned_slight_no_eyes = (len(eyes) == 0) and (offset > 25.0)
            result["gaze_ok"] = not (turned_far or turned_slight_no_eyes)
        else:
            result["gaze_ok"] = True
        return result

    def _filter_objects(self, raw_objects, frame_shape):
        """
        Apply generic sanity checks and a phone‑specific filter.
        - Remove detections with confidence < 0.2 (likely noise).
        - Drop objects whose centre lies outside the frame.
        - Phone‑specific: conf >= 0.35, area >= 5000, 1.2 ≤ h/w ≤ 2.5.
        - **Additional rule**: a phone must lie within the central 80 % of the horizontal axis
          (i.e., not merely beside the laptop). This reduces false positives when a phone
          is placed at the far left or right edge of the webcam view.
        Returns a list of dicts: {"type": label, "bbox": [x, y, w, h], "conf": conf}
        """
        h_frame, w_frame = frame_shape[:2]
        # Define safe horizontal zone (central 80 % of the width)
        safe_x_min = int(w_frame * 0.10)  # 10 % left margin
        safe_x_max = int(w_frame * 0.90)  # 10 % right margin
        filtered = []
        for obj in raw_objects:
            conf = obj.get("conf", 0)
            if conf < 0.2:
                continue
            x, y, w, h = obj["bbox"]
            # centre must be inside the image
            cx, cy = x + w / 2, y + h / 2
            if not (0 <= cx <= w_frame and 0 <= cy <= h_frame):
                continue
            label = obj.get("type")
            if label == "phone":
                # Enforce central safe zone for phones
                if not (safe_x_min <= cx <= safe_x_max):
                    continue
                area = w * h
                ar = h / max(w, 1)
                if not (conf >= 0.35 and area >= 5000 and 1.2 <= ar <= 2.5):
                    continue
            filtered.append(obj)
        print("[DEBUG] filtered objects:", filtered)
        return filtered

    def _filter_objects(self, raw_objects, frame_shape):
        """
        Apply generic sanity checks and a phone‑specific filter.
        - Remove detections with confidence < 0.2 (likely noise).
        - Drop objects whose centre lies outside the frame.
        - Phone‑specific: conf >= 0.35, area >= 5000, 1.2 ≤ h/w ≤ 2.5.
        - **Additional rule**: a phone must lie within the central 80 % of the horizontal axis
          (i.e., not merely beside the laptop). This reduces false positives when a phone
          is placed at the far left or right edge of the webcam view.
        Returns a list of dicts: {"type": label, "bbox": [x, y, w, h], "conf": conf}
        """
        h_frame, w_frame = frame_shape[:2]
        # Define safe horizontal zone (central 80 % of the width)
        safe_x_min = int(w_frame * 0.10)  # 10 % left margin
        safe_x_max = int(w_frame * 0.90)  # 10 % right margin
        filtered = []
        for obj in raw_objects:
            conf = obj.get("conf", 0)
            if conf < 0.2:
                continue
            x, y, w, h = obj["bbox"]
            # centre must be inside the image
            cx, cy = x + w / 2, y + h / 2
            if not (0 <= cx <= w_frame and 0 <= cy <= h_frame):
                continue
            label = obj.get("type")
            if label == "phone":
                # Enforce central safe zone for phones
                if not (safe_x_min <= cx <= safe_x_max):
                    continue
                area = w * h
                ar = h / max(w, 1)
                if not (conf >= 0.35 and area >= 5000 and 1.2 <= ar <= 2.5):
                    continue
            filtered.append(obj)
        print("[DEBUG] filtered objects:", filtered)
        return filtered
