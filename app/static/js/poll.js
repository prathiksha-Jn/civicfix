/* CivicFix — Lightweight Fetch API Polling (every 5s by default)
 * Note: This is standard HTTP polling, NOT WebSockets.
 */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const body = document.body;
    const enabled = body.dataset.pollEnabled === "1";
    const trackRef = body.dataset.trackRef || "";
    if (!enabled && !trackRef) return;

    const intervalMs = parseInt(body.dataset.pollInterval || "5000", 10) || 5000;
    let lastStatus = document.getElementById("track-status-badge")
      ? document.getElementById("track-status-badge").textContent.trim()
      : null;

    function renderNotifications(notes) {
      const list = document.getElementById("notif-list");
      if (!list || !Array.isArray(notes)) return;
      if (notes.length === 0) {
        list.innerHTML = '<div class="dd-item"><span>No notifications yet.</span></div>';
        return;
      }
      list.innerHTML = notes
        .map(function (n) {
          const cls = n.is_read ? "dd-item" : "dd-item unread";
          const href = n.url ? n.url : "#";
          return (
            '<a class="' + cls + '" href="' + href + '">' +
            "<strong>" + escapeHtml(n.title) + "</strong>" +
            "<span>" + escapeHtml(n.message) + " &middot; " + escapeHtml(n.created_at) + "</span>" +
            "</a>"
          );
        })
        .join("");
    }

    function escapeHtml(str) {
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function pollOnce() {
      const url = trackRef ? "/api/poll?ref=" + encodeURIComponent(trackRef) : "/api/poll";
      fetch(url, { credentials: "same-origin" })
        .then(function (res) {
          if (!res.ok) return null;
          return res.json();
        })
        .then(function (data) {
          if (!data) return;

          // Update notification badge & dropdown
          const badge = document.getElementById("notif-badge");
          if (badge) {
            badge.textContent = data.unread_count;
            badge.classList.toggle("hidden", data.unread_count <= 0);
          }
          if (data.authenticated) {
            renderNotifications(data.notifications);
          }

          // Update KPI counters dynamically by [data-kpi]
          if (data.kpis) {
            Object.keys(data.kpis).forEach(function (key) {
              document.querySelectorAll('[data-kpi="' + key + '"]').forEach(function (el) {
                el.textContent =
                  key === "resolution_rate"
                    ? data.kpis[key] + "%"
                    : key === "avg_resolution_hours"
                    ? data.kpis[key] + "h"
                    : data.kpis[key];
              });
            });
          }

          // Live updates on complaint tracking page
          if (data.complaint) {
            const c = data.complaint;
            const statusBadge = document.getElementById("track-status-badge");
            if (statusBadge && c.status !== lastStatus) {
              statusBadge.textContent = c.status;
              statusBadge.className = "badge status-" + c.status.toLowerCase().replace(/\s+/g, "-");
              if (lastStatus !== null && window.CivicFix) {
                CivicFix.toast("Live update: Status changed to " + c.status + ". Refreshing timeline…", "info");
                setTimeout(function () { window.location.reload(); }, 1200);
              }
              lastStatus = c.status;
            }
            const upEl = document.getElementById("track-upvote-count");
            if (upEl) upEl.textContent = c.upvote_count;
            const workerEl = document.getElementById("track-worker-name");
            if (workerEl && c.assigned_worker) workerEl.textContent = c.assigned_worker;
          }
        })
        .catch(function () {
          // Silently ignore transient network hiccups during polling
        });
    }

    setInterval(pollOnce, intervalMs);
  });
})();
