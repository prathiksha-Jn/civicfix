/**
 * CivicFix — Frontend Interactions & Near-Real-Time Polling Engine.
 * Uses Fetch API with configurable polling interval (default 5000ms).
 * Note: This is lightweight HTTP polling, not WebSocket communication.
 */

(function () {
  "use strict";

  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const CSRF_TOKEN = csrfMeta ? csrfMeta.getAttribute("content") : "";
  const POLL_INTERVAL = Number(window.CIVICFIX_POLL_MS || 5000);

  // Toast helper
  window.showToast = function (message, type = "info") {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 220ms";
      setTimeout(() => toast.remove(), 250);
    }, 3600);
  };

  // Confirmation modal dialog for destructive/sensitive actions
  const modal = document.getElementById("confirm-modal");
  const modalTitle = document.getElementById("confirm-modal-title");
  const modalBody = document.getElementById("confirm-modal-body");
  const modalOk = document.getElementById("confirm-modal-ok");
  const modalCancel = document.getElementById("confirm-modal-cancel");
  let pendingForm = null;

  document.addEventListener("submit", (e) => {
    const form = e.target;
    const msg = form.getAttribute("data-confirm");
    if (msg && !form.dataset.confirmed && modal) {
      e.preventDefault();
      pendingForm = form;
      modalTitle.textContent = form.getAttribute("data-confirm-title") || "Confirm Action";
      modalBody.textContent = msg;
      modal.classList.add("open");
    }
  });

  if (modalOk && modalCancel && modal) {
    modalOk.addEventListener("click", () => {
      modal.classList.remove("open");
      if (pendingForm) {
        pendingForm.dataset.confirmed = "1";
        pendingForm.submit();
        pendingForm = null;
      }
    });
    modalCancel.addEventListener("click", () => {
      modal.classList.remove("open");
      pendingForm = null;
    });
    modal.addEventListener("click", (e) => {
      if (e.target === modal) {
        modal.classList.remove("open");
        pendingForm = null;
      }
    });
  }

  // Mobile public navbar toggle
  const pubToggle = document.getElementById("public-nav-toggle");
  const pubLinks = document.getElementById("public-nav-links");
  if (pubToggle && pubLinks) {
    pubToggle.addEventListener("click", () => pubLinks.classList.toggle("open"));
  }

  // Dashboard sidebar collapse & mobile drawer
  const sidebar = document.getElementById("dashboard-sidebar");
  const sidebarBtn = document.getElementById("sidebar-toggle");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");
  if (sidebar && sidebarBtn) {
    sidebarBtn.addEventListener("click", () => {
      if (window.innerWidth <= 920) {
        sidebar.classList.toggle("mobile-open");
        sidebarBackdrop?.classList.toggle("open");
      } else {
        sidebar.classList.toggle("collapsed");
        try {
          localStorage.setItem("civicfix_sidebar_collapsed", sidebar.classList.contains("collapsed") ? "1" : "0");
        } catch (_) {}
      }
    });
    if (window.innerWidth > 920) {
      try {
        if (localStorage.getItem("civicfix_sidebar_collapsed") === "1") {
          sidebar.classList.add("collapsed");
        }
      } catch (_) {}
    }
    sidebarBackdrop?.addEventListener("click", () => {
      sidebar.classList.remove("mobile-open");
      sidebarBackdrop.classList.remove("open");
    });
  }

  // Dropdown menus (Notifications & Profile)
  document.querySelectorAll("[data-dropdown-toggle]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const targetId = btn.getAttribute("data-dropdown-toggle");
      const menu = document.getElementById(targetId);
      document.querySelectorAll(".dropdown-menu.open").forEach((m) => {
        if (m !== menu) m.classList.remove("open");
      });
      menu?.classList.toggle("open");
    });
  });
  document.addEventListener("click", () => {
    document.querySelectorAll(".dropdown-menu.open").forEach((m) => m.classList.remove("open"));
  });
  document.querySelectorAll(".dropdown-menu").forEach((m) => {
    m.addEventListener("click", (e) => e.stopPropagation());
  });

  // Mark all notifications read
  const markAllBtn = document.getElementById("mark-all-read-btn");
  if (markAllBtn) {
    markAllBtn.addEventListener("click", async () => {
      try {
        const res = await fetch("/api/notifications/read", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": CSRF_TOKEN },
          body: JSON.stringify({}),
        });
        if (res.ok) {
          updateNotifBadge(0);
          document.querySelectorAll(".notif-item.unread").forEach((el) => el.classList.remove("unread"));
          showToast("All notifications marked as read.");
        }
      } catch (_) {}
    });
  }

  // AJAX Upvote buttons
  document.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-upvote-ref]");
    if (!btn) return;
    e.preventDefault();
    const ref = btn.getAttribute("data-upvote-ref");
    if (!CSRF_TOKEN) {
      window.location.href = "/login";
      return;
    }
    btn.disabled = true;
    try {
      const res = await fetch(`/complaints/${encodeURIComponent(ref)}/upvote`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": CSRF_TOKEN,
          "X-Requested-With": "fetch",
        },
        body: JSON.stringify({}),
      });
      if (res.status === 401) {
        window.location.href = "/login";
        return;
      }
      const data = await res.json();
      if (res.ok && data.ok) {
        document.querySelectorAll(`[data-upvote-count="${ref}"]`).forEach((el) => {
          el.textContent = data.upvote_count;
        });
        const prioEl = document.getElementById("live-priority-badge");
        if (prioEl && data.priority) {
          prioEl.textContent = data.priority;
          prioEl.className = `badge priority-${data.priority.toLowerCase()}`;
        }
        const expEl = document.getElementById("live-priority-explanation");
        if (expEl && data.priority_explanation) {
          expEl.textContent = data.priority_explanation;
        }
        btn.classList.add("btn-primary");
        btn.classList.remove("btn-outline");
        showToast(data.message || "Upvote recorded!");
      } else {
        showToast(data.message || "Already upvoted.", "warning");
      }
    } catch (_) {
      showToast("Could not update upvote right now.", "error");
    } finally {
      btn.disabled = false;
    }
  });

  function updateNotifBadge(count) {
    const badge = document.getElementById("notif-badge-count");
    if (!badge) return;
    if (count > 0) {
      badge.textContent = count > 99 ? "99+" : String(count);
      badge.style.display = "grid";
    } else {
      badge.style.display = "none";
    }
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Near-real-time HTTP polling (every 5 seconds by default)
  let lastStatusSeen = null;
  let lastNotifCount = null;
  async function runPoll() {
    const trackEl = document.querySelector("[data-live-track-ref]");
    const ref = trackEl ? trackEl.getAttribute("data-live-track-ref") : "";
    if (!document.getElementById("notif-badge-count") && !ref) return;

    const url = ref ? `/api/poll?ref=${encodeURIComponent(ref)}` : "/api/poll";
    try {
      const res = await fetch(url, { headers: { "X-Requested-With": "fetch" } });
      if (!res.ok) return;
      const data = await res.json();

      if (data.authenticated) {
        updateNotifBadge(data.unread_count);
        if (lastNotifCount !== null && data.unread_count > lastNotifCount) {
          showToast(`You have ${data.unread_count} unread notification(s).`);
        }
        lastNotifCount = data.unread_count;

        const list = document.getElementById("notif-dropdown-list");
        if (list && Array.isArray(data.notifications)) {
          if (data.notifications.length === 0) {
            list.innerHTML = '<div class="empty-state" style="padding:1.5rem 1rem;"><div class="text-sm">All caught up! No notifications yet.</div></div>';
          } else {
            list.innerHTML = data.notifications
              .map(
                (n) => `<a href="${n.url || "#"}" class="notif-item ${n.is_read ? "" : "unread"}">
                  <div class="notif-item-title">${escapeHtml(n.title)}</div>
                  <div class="notif-item-msg">${escapeHtml(n.message)}</div>
                  <div class="text-xs text-muted" style="margin-top:0.2rem;">${escapeHtml(n.created_at)}</div>
                </a>`
              )
              .join("");
          }
        }

        // Update live KPI values on dashboard
        if (data.kpis) {
          Object.entries(data.kpis).forEach(([key, value]) => {
            document.querySelectorAll(`[data-kpi="${key}"]`).forEach((el) => {
              const suffix = el.getAttribute("data-kpi-suffix") || "";
              el.textContent = `${value}${suffix}`;
            });
          });
        }
      }

      // Live tracking complaint status update
      if (data.complaint) {
        const c = data.complaint;
        const statusBadge = document.getElementById("live-status-badge");
        if (statusBadge) {
          statusBadge.textContent = c.status;
          statusBadge.className = `badge status-${c.status.toLowerCase().replace(/\s+/g, "-")}`;
        }
        const workerEl = document.getElementById("live-assigned-worker");
        if (workerEl) workerEl.textContent = c.assigned_worker || "Unassigned";
        document.querySelectorAll(`[data-upvote-count="${c.reference_code}"]`).forEach((el) => {
          el.textContent = c.upvote_count;
        });
        if (lastStatusSeen && lastStatusSeen !== c.status) {
          showToast(`Status updated to ${c.status}! Refreshing timeline...`);
          setTimeout(() => window.location.reload(), 1200);
        }
        lastStatusSeen = c.status;
      }
    } catch (_) {
      // Silently ignore transient network hiccups during polling
    }
  }

  if (POLL_INTERVAL >= 1000 && (document.getElementById("notif-badge-count") || document.querySelector("[data-live-track-ref]"))) {
    runPoll();
    setInterval(runPoll, POLL_INTERVAL);
  }
})();
