// ============================================================
// BROWSER-SIDE AI PROCTOR  — v2  (Smart Cheat Detection)
// ─────────────────────────────────────────────────────────
// Improvements (Nov 2026):
//   • Identity-block overlay: when server reports identity_blocked=true,
//     a full-screen overlay pauses the exam and demands re-verification.
//   • Multiple-face alert: immediate critical banner + sound.
//   • Gaze away: shown as a warning banner only (never cancels).
//   • Object detection (phone/book): server confirms with multi-frame
//     debounce before firing; client shows critical/warning accordingly.
//   • Event cooldown prevents duplicate browser events within 2 s.
//   • Voice detection: warning-only, 12 s cooldown between warnings.
// ============================================================
(function () {
  "use strict";

  var attemptId  = document.getElementById("attemptId").value;
  var faceEnabled = document.getElementById("faceEnabled").value === "1";

  var alertEl        = document.getElementById("proctorAlert");
  var bannerEl       = document.getElementById("fastNotificationBanner");
  var bannerText     = document.getElementById("bannerText");
  var bannerIcon     = document.getElementById("bannerIcon");
  var tabBlockOverlay = document.getElementById("tabBlockOverlay");

  var camEl    = document.getElementById("proctCam");
  var camStream = null;
  var camTimer  = null;
  var bannerTimeout = null;

  // ── Identity-block overlay (injected if not present) ──────────────────
  var idBlockOverlay = document.getElementById("identityBlockOverlay");
  if (!idBlockOverlay) {
    idBlockOverlay = document.createElement("div");
    idBlockOverlay.id = "identityBlockOverlay";
    idBlockOverlay.style.cssText = [
      "position:fixed;top:0;left:0;width:100vw;height:100vh;",
      "background:rgba(10,10,30,0.97);z-index:11000;",
      "display:none;align-items:center;justify-content:center;",
      "flex-direction:column;backdrop-filter:blur(12px);"
    ].join("");
    idBlockOverlay.innerHTML = [
      '<div style="max-width:480px;text-align:center;padding:40px;',
        'background:#1e293b;border-radius:16px;border:2px solid #ef4444;',
        'box-shadow:0 0 40px rgba(239,68,68,0.4);">',
        '<i class="bi bi-person-x-fill" style="font-size:4rem;color:#ef4444;"></i>',
        '<h3 style="color:#fff;margin:16px 0 8px;">Identity Verification Failed</h3>',
        '<p id="idBlockMsg" style="color:#fca5a5;margin-bottom:24px;">',
          'Your face does not match the registered student.',
          ' Please look directly at the camera.',
        '</p>',
        '<button id="idRetryBtn" class="btn btn-danger btn-lg w-100">',
          '<i class="bi bi-camera-video me-2"></i>Retry Face Verification',
        '</button>',
      '</div>'
    ].join("");
    document.body.appendChild(idBlockOverlay);

    document.getElementById("idRetryBtn").addEventListener("click", function () {
      idBlockOverlay.style.display = "none";
      // Immediately send a fresh frame to re-verify
      sendFrame();
    });
  }

  function showIdentityBlock(msg) {
    var msgEl = document.getElementById("idBlockMsg");
    if (msgEl && msg) msgEl.textContent = msg;
    idBlockOverlay.style.display = "flex";
    playWarningSound(true);
  }

  function hideIdentityBlock() {
    idBlockOverlay.style.display = "none";
  }

  // ── Warning Sound ───────────────────────────────────────────────────
  function playWarningSound(isDanger) {
    try {
      var ctx  = new (window.AudioContext || window.webkitAudioContext)();
      var osc  = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = isDanger ? "sawtooth" : "sine";
      osc.frequency.setValueAtTime(isDanger ? 650 : 440, ctx.currentTime);
      gain.gain.setValueAtTime(0.14, ctx.currentTime);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + (isDanger ? 0.4 : 0.2));
    } catch (e) {}
  }

  // ── Fast Notification Banner ────────────────────────────────────────
  function showFastNotification(message, severity) {
    if (!bannerEl) { showAlert(message, severity); return; }
    var isDanger = (severity === "danger" || severity === "critical");
    bannerText.textContent = message;
    bannerEl.className = isDanger ? "banner-danger" : "banner-warning";
    if (bannerIcon) {
      bannerIcon.className = isDanger
        ? "bi bi-x-circle-fill fs-5"
        : "bi bi-exclamation-triangle-fill fs-5";
    }
    bannerEl.style.display = "block";
    playWarningSound(isDanger);
    if (bannerTimeout) clearTimeout(bannerTimeout);
    bannerTimeout = setTimeout(function () {
      bannerEl.style.display = "none";
    }, isDanger ? 6000 : 4500);
  }

  function showAlert(message, severity) {
    if (alertEl) {
      alertEl.textContent = message;
      alertEl.className = "proctor-alert" + (severity === "warning" ? " warning" : "");
      alertEl.style.display = "block";
      setTimeout(function () { alertEl.style.display = "none"; }, 3500);
    }
  }

  function markWarning(n) {
    ["w1", "w2", "w3"].forEach(function (id, i) {
      var el = document.getElementById(id);
      if (el) el.classList.toggle("filled", i < n);
    });
  }

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json(); });
  }

  // ── Browser-event violation recorder ───────────────────────────────
  var lastBrowserEventTime = 0;
  var lastBrowserEventType = "";
  var eventCooldownMs      = 2000;

  function recordEvent(type) {
    var now = Date.now();
    // Suppress duplicate / closely spaced identical events
    if (now - lastBrowserEventTime < eventCooldownMs) {
      if (type === "browser_minimize" &&
          (lastBrowserEventType === "tab_switch" || lastBrowserEventType === "fullscreen_exit")) {
        return Promise.resolve();
      }
      if (type === lastBrowserEventType) return Promise.resolve();
    }
    lastBrowserEventTime = now;
    lastBrowserEventType = type;

    return post("/api/proctor/event", { attempt_id: parseInt(attemptId, 10), type: type })
      .then(function (res) {
        if (!res.ok) return;
        var isDanger = res.cancelled;
        showFastNotification(res.alert || "Suspicious activity detected.",
                             isDanger ? "danger" : "warning");
        if (res.cancelled) {
          markWarning(3);
          setTimeout(function () { window.ExamApi.submit(true); }, 1000);
        }
      });
  }

  // ── Browser event listeners ─────────────────────────────────────────
  document.addEventListener("fullscreenchange", function () {
    if (!document.fullscreenElement) {
      recordEvent("fullscreen_exit");
      if (tabBlockOverlay) tabBlockOverlay.style.setProperty("display", "flex", "important");
    } else {
      if (tabBlockOverlay) tabBlockOverlay.style.setProperty("display", "none", "important");
    }
  });

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      recordEvent("tab_switch");
      if (tabBlockOverlay) tabBlockOverlay.style.setProperty("display", "flex", "important");
    }
  });

  window.addEventListener("blur", function () {
    if (!document.hidden && !document.hasFocus()) {
      recordEvent("browser_minimize");
      if (tabBlockOverlay) tabBlockOverlay.style.setProperty("display", "flex", "important");
    }
  });

  // ── Camera proctoring ───────────────────────────────────────────────
  function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    navigator.mediaDevices
      .getUserMedia({ video: { width: 320, height: 240 }, audio: false })
      .then(function (stream) {
        camStream = stream;
        camEl.srcObject = stream;
        camEl.play();
        // Send frame every 1.5 s — fast enough for real-time, not so fast as to spam
        if (camTimer) clearInterval(camTimer);
        camTimer = setInterval(sendFrame, 1500);
      })
      .catch(function () {
        showFastNotification("Camera unavailable. AI monitoring disabled.", "warning");
      });
  }

  // Track whether the identity block overlay is currently showing
  var _identityBlockActive = false;

  function sendFrame() {
    if (!camEl || !camEl.srcObject) return;
    var canvas = document.createElement("canvas");
    canvas.width  = 320;
    canvas.height = 240;
    canvas.getContext("2d").drawImage(camEl, 0, 0, 320, 240);
    var image = canvas.toDataURL("image/jpeg", 0.72);

    post("/api/proctor/frame", {
      attempt_id: attemptId,
      image:      image,
      identity:   faceEnabled
    }).then(function (res) {
      if (!res.ok) return;

      // ── Identity block: show overlay, pause exam ──────────────────
      if (res.identity_blocked && !_identityBlockActive) {
        _identityBlockActive = true;
        showIdentityBlock(
          "Your face does not match the registered student. " +
          "Please look directly at the camera for re-verification."
        );
      } else if (!res.identity_blocked && _identityBlockActive) {
        _identityBlockActive = false;
        hideIdentityBlock();
        showFastNotification("✓ Identity re-confirmed. Exam resumed.", "warning");
      }

      // ── Multiple-face critical alert ──────────────────────────────
      if (res.face_count > 1) {
        showFastNotification(
          "🚨 Multiple people detected! Only YOU may be in front of the camera.",
          "danger"
        );
      }

      // ── Standard alerts from server ───────────────────────────────
      if (res.alerts && res.alerts.length) {
        res.alerts.forEach(function (a) {
          // Skip multiple_faces / identity_mismatch — handled above
          if (a.message && a.message.indexOf("Multiple") === -1 &&
              a.message.indexOf("Identity") === -1) {
            var sev = (a.severity === "critical") ? "danger" : "warning";
            showFastNotification(a.message, sev);
          }
        });
      }

      // ── Object detected (phone/book) ──────────────────────────────
      if (res.objects_detected && res.objects_detected.length) {
        var types = res.objects_detected.map(function (o) { return o.type; });
        if (types.indexOf("phone") !== -1) {
          showFastNotification(
            "📱 Mobile phone detected! Remove it immediately.", "danger"
          );
        } else if (types.indexOf("book") !== -1) {
          showFastNotification(
            "📖 Book/notes detected. Remove all study materials.", "warning"
          );
        }
      }

      // ── Exam cancelled ────────────────────────────────────────────
      if (res.cancelled) {
        markWarning(3);
        showFastNotification(
          "Exam cancelled due to repeated violations. Your answers have been saved.",
          "danger"
        );
        setTimeout(function () { window.ExamApi.submit(true); }, 1200);
      }
    }).catch(function () {});
  }

  // ── Startup ─────────────────────────────────────────────────────────
  function start() {
    startCamera();
    startVoiceDetection();
    if (document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen().catch(function () {});
    }
  }
  start();

  // ============================================================
  // HUMAN VOICE DETECTION — Web Audio API (warning-only)
  // Detects genuine speech in the 85 – 3400 Hz band.
  // Requires 4 consecutive positive frames before warning fires.
  // 12 s cooldown between consecutive warnings.
  // NEVER cancels the exam.
  // ============================================================
  var _voiceAudioCtx    = null;
  var _voiceMicStream   = null;
  var _voiceAnalyser    = null;
  var _voiceConsecutive = 0;
  var _voiceThreshold   = 4;          // consecutive frames before warn
  var _voiceCooldownUntil = 0;
  var _voiceCooldownMs    = 12000;    // 12 s between warnings
  var _voiceInterval      = null;

  function startVoiceDetection() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    navigator.mediaDevices.getUserMedia({ audio: true, video: false })
      .then(function (micStream) {
        _voiceMicStream = micStream;
        _voiceAudioCtx  = new (window.AudioContext || window.webkitAudioContext)();
        var source      = _voiceAudioCtx.createMediaStreamSource(micStream);
        _voiceAnalyser  = _voiceAudioCtx.createAnalyser();
        _voiceAnalyser.fftSize = 2048;
        _voiceAnalyser.smoothingTimeConstant = 0.5;
        source.connect(_voiceAnalyser);
        _voiceInterval = setInterval(analyseVoice, 500);
      })
      .catch(function () {});
  }

  function analyseVoice() {
    if (!_voiceAnalyser) return;
    var bufLen  = _voiceAnalyser.frequencyBinCount;
    var dataArr = new Uint8Array(bufLen);
    _voiceAnalyser.getByteFrequencyData(dataArr);

    var sampleRate = _voiceAudioCtx.sampleRate;
    var binHz      = sampleRate / _voiceAnalyser.fftSize;
    var lo         = Math.floor(85   / binHz);
    var hi         = Math.ceil (3400 / binHz);

    var speechEnergy = 0;
    for (var i = lo; i <= hi && i < bufLen; i++) speechEnergy += dataArr[i];
    var avgSpeech = speechEnergy / (hi - lo + 1);

    var noiseEnergy = 0, noiseBins = 0;
    for (var j = 0; j < bufLen; j++) {
      if (j < lo || j > hi) { noiseEnergy += dataArr[j]; noiseBins++; }
    }
    var avgNoise = noiseBins > 0 ? noiseEnergy / noiseBins : 0;

    var isSpeech = avgSpeech > 18 && avgSpeech > avgNoise * 1.8;
    if (isSpeech) {
      _voiceConsecutive++;
      if (_voiceConsecutive >= _voiceThreshold) {
        _voiceConsecutive = 0;
        var now = Date.now();
        if (now >= _voiceCooldownUntil) {
          _voiceCooldownUntil = now + _voiceCooldownMs;
          onVoiceDetected();
        }
      }
    } else {
      _voiceConsecutive = Math.max(0, _voiceConsecutive - 1);
    }
  }

  function onVoiceDetected() {
    showFastNotification(
      "\uD83C\uDFA4 Voice detected! Please stay silent during the exam.",
      "warning"
    );
    fetch("/api/proctor/voice_warn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ attempt_id: parseInt(attemptId, 10) })
    }).catch(function () {});
  }
})();
