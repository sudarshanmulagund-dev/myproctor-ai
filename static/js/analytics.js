// ============================================================
// Analytics charts (Chart.js)
// ============================================================
(function () {
  "use strict";

  function fillStats(data) {
    document.querySelectorAll("[data-k]").forEach(function (el) {
      var k = el.getAttribute("data-k");
      if (data[k] !== undefined) {
        var v = data[k];
        el.textContent = (k === "avg_score") ? v + "%" : v;
      }
    });
  }

  fetch("/api/admin/analytics", { headers: { "Accept": "application/json" } })
    .then(function (r) { return r.json(); })
    .then(function (data) {
      if (!data || !data.ok) { document.body.insertAdjacentHTML("beforeend", '<div class="alert alert-danger">Analytics unavailable.</div>'); return; }
      fillStats(data);

      var palette = ["#4CAF50", "#ef4444"];
      new Chart(document.getElementById("passFail"), {
        type: "doughnut",
        data: { labels: ["Passed", "Failed"], datasets: [{ data: [data.passed, data.failed], backgroundColor: ["#22c55e", "#ef4444"] }] },
        options: { plugins: { legend: { labels: { color: "#cbd5e1" } } } }
      });

      var bd = data.behaviour || {};
      new Chart(document.getElementById("behaviour"), {
        type: "doughnut",
        data: {
          labels: ["Good", "Warning", "Cancelled"],
          datasets: [{ data: [bd.Good || 0, bd.Warning || 0, bd.Cancelled || 0], backgroundColor: ["#22c55e", "#f59e0b", "#ef4444"] }]
        },
        options: { plugins: { legend: { labels: { color: "#cbd5e1" } } } }
      });

      new Chart(document.getElementById("violations"), {
        type: "bar",
        data: {
          labels: data.type_labels,
          datasets: [{ label: "Violations", data: data.type_values, backgroundColor: "#818cf8" }]
        },
        options: {
          plugins: { legend: { display: false } },
          scales: {
            x: { ticks: { color: "#cbd5e1" }, grid: { color: "rgba(148,163,184,.15)" } },
            y: { beginAtZero: true, ticks: { color: "#cbd5e1", stepSize: 1 }, grid: { color: "rgba(148,163,184,.15)" } }
          }
        }
      });
    })
    .catch(function () {
      document.body.insertAdjacentHTML("beforeend", '<div class="alert alert-danger">Could not load analytics.</div>');
    });
})();