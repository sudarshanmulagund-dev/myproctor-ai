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
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(50, 50)
        )
        if len(faces) == 0:
            profiles = self.profile_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=6, minSize=(50, 50))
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
    # Object detection for cheating objects (phone, book, etc.) using OpenCV
    # ------------------------------------------------------------------
    def detect_objects(self, frame_b64):
        """
        Detect potential cheating objects (phones, books, notes) in the frame.
        Returns a list of detected objects with their types and bounding boxes.
        """
        return self._detect_objects_traditional(frame_b64)

    def _detect_objects_traditional(self, frame_b64):
        """
        OpenCV-based object detection tuned for mobile phones and notes/books.
        Masks out face AND chest/torso to prevent false positives from shirts/collars.
        """
        frame = self.frame_from_b64(frame_b64)
        if frame is None:
            return []

        h_frame, w_frame = frame.shape[:2]
        frame_area = h_frame * w_frame
        detected_objects = []

        # Find faces to mask them out, plus the chest/collar region below
        faces = self.detect_faces(frame)
        mask_face = np.ones((h_frame, w_frame), dtype=np.uint8) * 255
        for (fx, fy, fw, fh) in faces:
            margin_x = int(fw * 0.3)
            margin_y = int(fh * 0.2)
            x1 = max(0, fx - margin_x)
            y1 = max(0, fy - margin_y)
            x2 = min(w_frame, fx + fw + margin_x)
            # Mask down into torso/chest to block shirt buttons, white collars & clothing reflections
            y2_torso = min(h_frame, fy + int(fh * 2.3))
            mask_face[y1:y2_torso, x1:x2] = 0

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray_masked = cv2.bitwise_and(gray, gray, mask=mask_face)

        # --- Signal 1: Bright Screen Glow (Active Phone Screen) ---
        # High threshold (215) ensures only active electronic displays trigger, not ambient objects
        _, bright_mask = cv2.threshold(gray_masked, 215, 255, cv2.THRESH_BINARY)
        bright_contours, _ = cv2.findContours(
            bright_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        for cnt in bright_contours:
            area = cv2.contourArea(cnt)
            # Must be plausible phone screen size (1.2% to 22% of camera frame)
            if area < frame_area * 0.012 or area > frame_area * 0.22:
                continue
            peri = cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, 0.05 * peri, True)
            if 4 <= len(approx) <= 7:
                x, y, bw, bh = cv2.boundingRect(cnt)
                ar = float(bw) / bh if bh > 0 else 0
                # True smartphone aspect ratios: 16:9, 18:9, 19.5:9 (portrait ~0.42-0.65, landscape ~1.55-2.30)
                if (0.42 <= ar <= 0.65 and bh >= 45 and bw >= 24) or (1.55 <= ar <= 2.30 and bw >= 45 and bh >= 24):
                    detected_objects.append({
                        "type": "phone",
                        "confidence": 0.88,
                        "bbox": (int(x), int(y), int(bw), int(bh))
                    })
                    break

        # --- Signal 2: Geometric Contours (Handset Body & Notebooks/Paper) ---
        blurred = cv2.GaussianBlur(gray_masked, (5, 5), 0)
        edged = cv2.Canny(blurred, 45, 120)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edged = cv2.dilate(edged, kernel, iterations=1)
        contours, _ = cv2.findContours(edged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        phone_found = any(o["type"] == "phone" for o in detected_objects)

        for contour in contours:
            area = cv2.contourArea(contour)
            if area < frame_area * 0.015 or area > frame_area * 0.35:
                continue
            peri = cv2.arcLength(contour, True)
            approx = cv2.approxPolyDP(contour, 0.045 * peri, True)
            if 4 <= len(approx) <= 6:
                x, y, bw, bh = cv2.boundingRect(contour)
                ar = float(bw) / bh if bh > 0 else 0

                # Check phone contour (vertical handset or horizontal screen)
                if not phone_found and ((0.42 <= ar <= 0.65 and bh >= 50 and bw >= 26) or
                                        (1.55 <= ar <= 2.25 and bw >= 50 and bh >= 26)):
                    detected_objects.append({
                        "type": "phone",
                        "confidence": 0.78,
                        "bbox": (int(x), int(y), int(bw), int(bh))
                    })
                    phone_found = True
                # Check book/notes paper contour (must be a substantial rectangle, min 4% of frame)
                elif (0.70 <= ar <= 1.45) and bw >= 65 and bh >= 50 and area >= frame_area * 0.04:
                    detected_objects.append({
                        "type": "book",
                        "confidence": 0.72,
                        "bbox": (int(x), int(y), int(bw), int(bh))
                    })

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