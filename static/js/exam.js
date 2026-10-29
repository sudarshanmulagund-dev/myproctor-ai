// ============================================================
// EXAM page logic: timer, questions, navigation, autosave, submit
// ============================================================
(function () {
  "use strict";

  var attemptId = document.getElementById("attemptId").value;
  var examId = document.getElementById("examId").value;

  var questions = [];
  var answers = {};            // question_id -> option key
  var current = 0;
  var endTime = null;
  var timerInt = null;
  var submitted = false;

  var qIdxEl = document.getElementById("qIdx");
  var qTotalEl = document.getElementById("qTotal");
  var qMarksEl = document.getElementById("qMarks");
  var qTextEl = document.getElementById("qText");
  var optionsEl = document.getElementById("options");
  var paletteEl = document.getElementById("palette");
  var timerEl = document.getElementById("timer");

  function post(url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json(); });
  }

  // ---------------- load / start exam ----------------
  function loadExam() {
    return post("/api/exam/start", { exam_id: parseInt(examId, 10) }).then(function (res) {
      if (!res.ok) { throw new Error(res.error || "Failed to load exam"); }
      attemptId = res.attempt_id;
      questions = res.questions || [];
      qTotalEl.textContent = questions.length;
      endTime = Date.now() + (res.duration_minutes * 60 * 1000);
      updatePalette();
      showQuestion(0);
      startTimer();
      
      // Request fullscreen mode
      requestFullscreen();
      
      return res;
    });
  }
  
  // Request fullscreen on the document
  function requestFullscreen() {
    var elem = document.documentElement;
    if (elem.requestFullscreen) {
      elem.requestFullscreen();
    } else if (elem.webkitRequestFullscreen) { /* Safari */
      elem.webkitRequestFullscreen();
    } else if (elem.msRequestFullscreen) { /* IE11 */
      elem.msRequestFullscreen();
    }
  }

  // ---------------- rendering ----------------
  function showQuestion(i) {
    if (i < 0 || i >= questions.length) return;
    current = i;
    var q = questions[i];
    qIdxEl.textContent = i + 1;
    qMarksEl.textContent = q.marks;
    qTextEl.textContent = q.text;

    optionsEl.innerHTML = q.options.map(function (opt) {
      return '<div class="option-item" data-key="' + opt.key + '">' +
        '<span class="badge text-bg-primary me-2">' + opt.key + '</span>' + opt.text + "</div>";
    }).join("");

    var selected = answers[q.id];
    Array.prototype.forEach.call(optionsEl.children, function (el) {
      if (el.getAttribute("data-key") === selected) el.classList.add("selected");
      el.addEventListener("click", function () { selectOption(q.id, el); });
    });

    document.getElementById("prevBtn").disabled = (i === 0);
    document.getElementById("nextBtn").innerHTML =
      i === questions.length - 1 ? "Finish <i class='bi bi-check2 ms-1'></i>" : "Next <i class='bi bi-arrow-right ms-1'></i>";
    updatePalette();
  }

  function selectOption(qid, el) {
    var key = el.getAttribute("data-key");
    Array.prototype.forEach.call(optionsEl.querySelectorAll(".option-item"), function (o) {
      o.classList.remove("selected");
    });
    el.classList.add("selected");
    answers[qid] = key;
    updatePalette();
    saveAnswers();
  }

 function updatePalette() {
    if (!questions.length) return;

    paletteEl.innerHTML = questions.map(function (q, i) {
        var cls = "pnum";

        if (answers[q.id]) {
            cls += " answered";
        }

        if (i === current) {
            cls += " current";
        }

        return '<button type="button" class="' + cls + '" data-i="' + i + '">' +
               (i + 1) +
               '</button>';
    }).join("");

    Array.prototype.forEach.call(paletteEl.children, function (p) {
        p.addEventListener("click", function () {
            showQuestion(
                parseInt(p.getAttribute("data-i"), 10)
            );
        });
    });
}
  // ---------------- navigation ----------------
  document.getElementById("prevBtn").addEventListener("click", function () { showQuestion(current - 1); });
  document.getElementById("nextBtn").addEventListener("click", function () {
    if (current < questions.length - 1) showQuestion(current + 1);
    else submit(false);
  });

  // ---------------- timer ----------------
  var timerInt = null;
  function tickT() {
    var left = Math.max(0, Math.floor((endTime - Date.now()) / 1000));
    var m = String(Math.floor(left / 60)).padStart(2, "0");
    var s = String(left % 60).padStart(2, "0");
    timerEl.textContent = m + ":" + s;
    if (left <= 60) timerEl.style.color = "#ef4444";
    if (left <= 0) { clearInterval(timerInt); submit(true); }
  }
  function startTimer() {
    tickT();
    timerInt = setInterval(tickT, 1000);
  }

  // ---------------- autosave ----------------
  function saveAnswers() {
    return post("/api/exam/autosave", { attempt_id: parseInt(attemptId, 10), answers: answers });
  }
  setInterval(function () { if (!submitted) saveAnswers(); }, 10000);
  window.addEventListener("beforeunload", function () { if (!submitted) saveAnswers(); });

  // ---------------- submit ----------------
  function submit(cancel) {
    if (submitted) return;
    submitted = true;
    clearInterval(timerInt);
    return saveAnswers().then(function () {
      return post("/api/exam/submit", {
        attempt_id: parseInt(attemptId, 10),
        cancel: cancel === true,
        auto: cancel === true
      });
    }).then(function (res) {
      if (res.ok) window.location.href = "/student/result/" + res.attempt_id;
      else alert("Failed to submit. Try again.");
    }).catch(function () { alert("Submission failed."); });
  }
  document.getElementById("submitBtn").addEventListener("click", function () {
    if (confirm("Are you sure you want to submit the exam?")) submit(false);
  });

  // expose for proctor.js
  window.ExamApi = { submit: submit };

  // ---------------- keyboard shortcuts ----------------
  document.addEventListener("keydown", function (e) {
    if (e.key === "ArrowLeft") showQuestion(current - 1);
    if (e.key === "ArrowRight") showQuestion(current + 1);
  });

  loadExam().catch(function (e) {
    alert(e.message);
    window.location.href = "/student/dashboard";
  });
})();