// ============================================================
// BROWSER-SIDE AI PROCTOR
// Handles: tab switching, fullscreen exit, browser minimise,
//          real-time webcam frame analysis + fast alerts,
//          human voice detection (warning-only, never cancel).
// Strict Cancellation: Only on 2 phone detections or 2 minimises.
// Gaze / looking away / voice: Shows fast warning alerts only.
// ============================================================
(function () {
  "use strict";

  var attemptId = document.getElementById("attemptId").value;
  var faceEnabled = document.getElementById("faceEnabled").value === "1";
  var maxWarnings = 3;

  var warnings = 0;
  var alertEl = document.getElementById("proctorAlert");
  var bannerEl = document.getElementById("fastNotificationBanner");
  var bannerText = document.getElementById("bannerText");
  var bannerIcon = document.getElementById("bannerIcon");
  var tabBlockOverlay = document.getElementById("tabBlockOverlay");

  var camEl = document.getElementById("proctCam");
  var camStream = null;
  var camTimer = null;
  var bannerTimeout = null;

  // ---------- Web Audio API Beep for Fast Warning Alerts ----------
  function playWarningSound(isDanger) {
    try {
      var ctx = new (window.AudioContext || window.webkitAudioContext)();
      var osc = ctx.createOscillator();
      var gain = ctx.createGain();
      osc.type = isDanger ? "sawtooth" : "sine";
      osc.frequency.setValueAtTime(isDanger ? 600 : 440, ctx.currentTime);
      gain.gain.setValueAtTime(0.15, ctx.currentTime);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + (isDanger ? 0.35 : 0.2));
    } catch (e) {
      // AudioContext might be restricted prior to gesture
    }
  }

  // ---------- Fast Notification Banner ----------
  function showFastNotification(message, severity) {
    if (!bannerEl) {
      showAlert(message, severity);
      return;
    }
    var isDanger = (severity === "danger" || severity === "critical");
    bannerText.textContent = message;
    bannerEl.className = isDanger ? "banner-danger" : "banner-warning";
    if (bannerIcon) {
      bannerIcon.className = isDanger ? "bi bi-x-circle-fill fs-5" : "bi bi-exclamation-triangle-fill fs-5";
    }
    bannerEl.style.display = "block";
    playWarningSound(isDanger);

    if (bannerTimeout) clearTimeout(bannerTimeout);
    bannerTimeout = setTimeout(function () {
      bannerEl.style.display = "none";
    }, 4500);
  }

  function showAlert(message, severity) {
    if (alertEl) {
      alertEl.textContent = message;
      alertEl.className = "proctor-alert";
      if (severity === "warning") alertEl.classList.add("warning");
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

  // ---------- record a browser-side violation (with anti-duplicate debounce) ----------
  var lastBrowserEventTime = 0;
  var lastBrowserEventType = "";
  var eventCooldownMs = 1800;

  function recordEvent(type) {
    var now = Date.now();
    // Prevent double penalties: if an event just occurred within 1.8s, suppress duplicates
    if (now - lastBrowserEventTime < eventCooldownMs) {
      // Suppress blur/minimize if tab_switch or fullscreen_exit just happened
      if (type === "browser_minimize" && (lastBrowserEventType === "tab_switch" || lastBrowserEventType === "fullscreen_exit")) {
        return Promise.resolve();
      }
      // Suppress identical rapid-fire duplicate events
      if (type === lastBrowserEventType) {
        return Promise.resolve();
      }
    }
    lastBrowserEventTime = now;
    lastBrowserEventType = type;

    return post("/api/proctor/event", { attempt_id: parseInt(attemptId, 10), type: type })
      .then(function (res) {
        if (!res.ok) return;
        var isDanger = res.cancelled;
        showFastNotification(res.alert || "Suspicious activity detected.", isDanger ? "danger" : "warning");
        if (res.cancelled) {
          markWarning(3);
          setTimeout(function () { window.ExamApi.submit(true); }, 1000);
        }
      });
  }

  // ---------- browser event listeners for Tab / Window ----------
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
    // Only fire minimize if document is NOT hidden (prevent double event with tab_switch)
    // and verify window truly lost document focus
    if (!document.hidden && !document.hasFocus()) {
      recordEvent("browser_minimize");
      if (tabBlockOverlay) tabBlockOverlay.style.setProperty("display", "flex", "important");
    }
  });

  // ---------- real-time camera proctoring ----------
  function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 }, audio: false })
      .then(function (stream) {
        camStream = stream;
        camEl.srcObject = stream;
        camEl.play();
        // Send frames every 1.2 seconds for fast real-time feedback
        var frameInterval = 1200;
        if (camTimer) clearInterval(camTimer);
        camTimer = setInterval(function () { sendFrame(); }, frameInterval);
      })
      .catch(function () { showFastNotification("Camera unavailable. Monitoring disabled.", "warning"); });
  }

  function sendFrame() {
    if (!camEl || !camEl.srcObject) return;
    var canvas = document.createElement("canvas");
    canvas.width = 320; canvas.height = 240;
    canvas.getContext("2d").drawImage(camEl, 0, 0, 320, 240);
    var image = canvas.toDataURL("image/jpeg", 0.7);

    post("/api/proctor/frame", { attempt_id: attemptId, image: image, identity: faceEnabled })
      .then(function (res) {
        if (!res.ok) return;
        if (res.alerts && res.alerts.length) {
          var alertMsg = res.alerts[0].message;
          var alertSev = res.alerts[0].severity === "critical" ? "danger" : "warning";
          showFastNotification(alertMsg, alertSev);
        }
        if (res.cancelled) {
          markWarning(3);
          showFastNotification("Exam cancelled. Cheating attempts detected. Your answers have been saved.", "danger");
          setTimeout(function () { window.ExamApi.submit(true); }, 1200);
        }
      })
      .catch(function () {});
  }

  // ---------- start ----------
  function start() {
    startCamera();
    startVoiceDetection();
    if (document.documentElement.requestFullscreen) {
      document.documentElement.requestFullscreen().catch(function () {});
    }
  }
  start();

  // ============================================================
  // HUMAN VOICE DETECTION — Web Audio API
  // Only flags genuine human speech (85–3400 Hz band).
  // Requires CONSECUTIVE detections before warning fires.
  // WARNING ONLY — never cancels the exam.
  // ============================================================
  var _voiceAudioCtx = null;
  var _voiceMicStream = null;
  var _voiceAnalyser = null;
  var _voiceConsecutive = 0;        // consecutive speech frames
  var _voiceThreshold = 4;          // frames needed before warning
  var _voiceCooldownUntil = 0;      // suppress repeat warnings
  var _voiceCooldownMs = 12000;     // 12 s between warnings
  var _voiceInterval = null;

  function startVoiceDetection() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;

    navigator.mediaDevices.getUserMedia({ audio: true, video: false })
      .then(function (micStream) {
        _voiceMicStream = micStream;

        _voiceAudioCtx = new (window.AudioContext || window.webkitAudioContext)();
        var source = _voiceAudioCtx.createMediaStreamSource(micStream);

        _voiceAnalyser = _voiceAudioCtx.createAnalyser();
        _voiceAnalyser.fftSize = 2048;          // 1024 frequency bins
        _voiceAnalyser.smoothingTimeConstant = 0.5;
        source.connect(_voiceAnalyser);

        // Poll every 500 ms
        _voiceInterval = setInterval(analyseVoice, 500);
      })
      .catch(function () {
        // Mic permission denied or unavailable — silently skip
      });
  }

  function analyseVoice() {
    if (!_voiceAnalyser) return;

    var bufLen = _voiceAnalyser.frequencyBinCount;  // = fftSize/2 = 1024
    var dataArr = new Uint8Array(bufLen);
    _voiceAnalyser.getByteFrequencyData(dataArr);

    var sampleRate = _voiceAudioCtx.sampleRate;     // typically 44100 Hz
    var binHz = sampleRate / (_voiceAnalyser.fftSize); // Hz per bin

    // Human speech occupies ~85 Hz – 3400 Hz
    var speechLow  = Math.floor(85   / binHz);
    var speechHigh = Math.ceil (3400 / binHz);

    // Sum energy inside speech band
    var speechEnergy = 0;
    for (var i = speechLow; i <= speechHigh && i < bufLen; i++) {
      speechEnergy += dataArr[i];
    }
    var speechBins = speechHigh - speechLow + 1;
    var avgSpeech = speechEnergy / speechBins;  // 0–255

    // Sum energy outside speech band (background noise baseline)
    var noiseEnergy = 0;
    var noiseBins = 0;
    for (var j = 0; j < bufLen; j++) {
      if (j < speechLow || j > speechHigh) {
        noiseEnergy += dataArr[j];
        noiseBins++;
      }
    }
    var avgNoise = noiseBins > 0 ? noiseEnergy / noiseBins : 0;

    // Speech detected only if:
    //  1. Average speech-band energy is above a minimum threshold (not silence)
    //  2. Speech energy is meaningfully above background noise (SNR check)
    var minSpeechLevel = 18;    // below this = silence
    var snrRatio       = 1.8;   // speech must be 1.8x louder than noise

    var isSpeech = (avgSpeech > minSpeechLevel) && (avgSpeech > avgNoise * snrRatio);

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
      // Reset streak on silence — avoids counting across separate sound events
      _voiceConsecutive = Math.max(0, _voiceConsecutive - 1);
    }
  }

  function onVoiceDetected() {
    // Show warning banner — NEVER cancel the exam for voice
    showFastNotification(
      "\uD83C\uDFA4 Voice detected! Please stay silent during the exam.",
      "warning"
    );
    // Report to backend as a warning-only violation
    fetch("/api/proctor/voice_warn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ attempt_id: parseInt(attemptId, 10) })
    }).catch(function () {});
  }
})();