// ============================================================
// Shared webcam face capture helper
// Used for: registration face enrolment and login face verify.
// ============================================================
(function () {
  "use strict";

  window.FaceCapture = {
    _stream: null,

    start: function (videoEl) {
      return navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false })
        .then(function (stream) {
          window.FaceCapture._stream = stream;
          videoEl.srcObject = stream;
          return videoEl.play();
        })
        .catch(function () {
          throw new Error("Camera access denied. Please allow webcam permissions.");
        });
    },

    stop: function () {
      if (window.FaceCapture._stream) {
        window.FaceCapture._stream.getTracks().forEach(function (t) { t.stop(); });
        window.FaceCapture._stream = null;
      }
    },

    // Captures the current video frame as a base64 JPEG data URL
    snapshot: function (videoEl) {
      var canvas = document.createElement("canvas");
      var w = videoEl.videoWidth || 640;
      var h = videoEl.videoHeight || 480;
      canvas.width = w;
      canvas.height = h;
      var ctx = canvas.getContext("2d");
      ctx.drawImage(videoEl, 0, 0, w, h);
      return canvas.toDataURL("image/jpeg", 0.85);
    },

    // POST image to an endpoint and call callbacks
    submit: function (url, payload) {
      return fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }).then(function (r) { return r.json(); });
    },

    // live loop that checks a frame each interval, calls check(frame) -> Promise<bool>
    monitor: function (videoEl, intervalMs, check) {
      var timer = setInterval(function () {
        if (!videoEl.srcObject) return;
        check(window.FaceCapture.snapshot(videoEl));
      }, intervalMs);
      return timer;
    },
  };
})();