/* CivicFix — Chart.js Integration Helpers (Offline-ready via local vendor bundle) */

(function () {
  "use strict";

  const PALETTE = ["#4F46E5", "#14B8A6", "#F59E0B", "#0284C7", "#DC2626", "#16A34A", "#7C3AED"];

  window.CivicFixCharts = {
    bar: function (canvasId, labels, values, label, color) {
      const el = document.getElementById(canvasId);
      if (!el || typeof Chart === "undefined") return null;
      return new Chart(el, {
        type: "bar",
        data: {
          labels: labels,
          datasets: [
            {
              label: label || "Count",
              data: values,
              backgroundColor: color || PALETTE,
              borderRadius: 6,
              maxBarThickness: 42,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#F1F5F9" } },
            x: { grid: { display: false } },
          },
        },
      });
    },

    doughnut: function (canvasId, labels, values) {
      const el = document.getElementById(canvasId);
      if (!el || typeof Chart === "undefined") return null;
      return new Chart(el, {
        type: "doughnut",
        data: {
          labels: labels,
          datasets: [
            {
              data: values,
              backgroundColor: PALETTE,
              borderWidth: 2,
              borderColor: "#FFFFFF",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "64%",
          plugins: {
            legend: { position: "bottom", labels: { boxWidth: 12, padding: 12, font: { size: 11 } } },
          },
        },
      });
    },
  };
})();
