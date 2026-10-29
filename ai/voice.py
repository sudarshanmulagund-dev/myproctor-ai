# ============================================================
# Voice Detection
# Uses SpeechRecognition + PyAudio to monitor the microphone.
# PyAudio provides no wheels on newer Python on Windows, so it
# is imported lazily. When unavailable the detector reports
# "disabled" and the proctor gracefully continues with camera
# based checks.
# ============================================================

class VoiceDetector:
    def __init__(self):
        self._audio = None
        self._recognizer = None
        self._mic = None
        try:
            import speech_recognition as sr
            import pyaudio  # noqa: F401  (import succeeds only if capture backend exists)
            # quick self-test against a stream
            p = pyaudio.PyAudio()
            p.terminate()
            self._recognizer = sr.Recognizer()
            self._available = True
        except Exception as exc:
            print("[Voice] Microphone capture unavailable: %s" % exc)
            self._available = False

    @property
    def available(self):
        return self._available

    def listen(self, timeout=1.5, phrase_time_limit=2.0):
        """Try to capture audio. Returns (speech_detected, transcription_or_none)."""
        if not self._available:
            return False, None
        try:
            with self._mic as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=0.3)
                audio = self._recognizer.listen(
                    source, timeout=timeout, phrase_time_limit=phrase_time_limit)
            try:
                text = self._recognizer.recognize_google(audio)
                return True, text
            except sr.UnknownValueError:
                # audio captured but no speech recognised -> talking/ambient noise
                return True, None
            except sr.RequestError:
                return False, None
        except sr.WaitTimeoutError:
            return False, None
        except Exception:
            return False, None


voice_detector = VoiceDetector()