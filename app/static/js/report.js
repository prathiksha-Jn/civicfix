/* CivicFix — Live Smart Categorization & Duplicate Detection on Report Form */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("report-form");
    if (!form) return;

    const titleEl = document.getElementById("title");
    const descEl = document.getElementById("description");
    const wardEl = document.getElementById("ward_id");
    const addrEl = document.getElementById("address");
    const catCards = document.querySelectorAll(".cat-select-card");
    const smartBox = document.getElementById("smart-suggestion");
    const dupBox = document.getElementById("live-duplicates");

    let timer = null;
    let userPickedCategory = false;

    function getSelectedCatId() {
      const checked = form.querySelector('input[name="category_id"]:checked');
      return checked ? checked.value : null;
    }

    function selectCategoryCard(catId) {
      catCards.forEach(function (card) {
        const radio = card.querySelector("input");
        const match = String(radio.value) === String(catId);
        radio.checked = match;
        card.classList.toggle("selected", match);
      });
    }

    catCards.forEach(function (card) {
      card.addEventListener("click", function () {
        userPickedCategory = true;
        selectCategoryCard(card.querySelector("input").value);
        scheduleAnalyze();
      });
    });

    function runAnalyze() {
      const title = titleEl.value.trim();
      const desc = descEl.value.trim();
      const addr = addrEl.value.trim();
      const wardId = wardEl.value;
      if ((title + desc).length < 6 && addr.length < 4) return;

      fetch("/api/smart/analyze", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": CivicFix.getCsrfToken(),
        },
        body: JSON.stringify({
          title: title,
          description: desc,
          address: addr,
          ward_id: wardId || null,
          category_id: userPickedCategory ? getSelectedCatId() : null,
        }),
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (data.category && data.category.id && data.category.auto_matched && !userPickedCategory) {
            selectCategoryCard(data.category.id);
          }

          if (smartBox && data.category) {
            const kw = (data.category.matched_keywords || []).slice(0, 4).join(", ");
            smartBox.style.display = "block";
            smartBox.innerHTML =
              "<strong>Smart Engine Preview:</strong> " +
              (data.category.auto_matched
                ? "Auto-detected <b>" + data.category.name + "</b> → " + data.category.department +
                  (kw ? " (matched: " + kw + ")" : "")
                : "Select a category above or add more keywords.") +
              " &middot; Initial Priority: <span class=\"badge prio-" + data.priority.priority.toLowerCase() + "\">" +
              data.priority.priority + " (" + data.priority.score + " pts)</span>";
          }

          if (dupBox) {
            const dupes = data.duplicates || [];
            if (dupes.length === 0) {
              dupBox.innerHTML = "";
              return;
            }
            dupBox.innerHTML =
              '<div class="alert alert-warning" style="margin-bottom:0.65rem;"><strong>Possible duplicate issues found!</strong> Consider upvoting an existing complaint below to boost its priority instead of creating a duplicate.</div>' +
              dupes
                .map(function (d) {
                  return (
                    '<div class="dup-card">' +
                    '<div><strong style="font-size:0.9rem;">' + d.title + '</strong>' +
                    '<div style="font-size:0.78rem;color:#78350F;">' + d.reference_code + " &middot; " +
                    d.address + " &middot; <b>" + d.similarity_pct + "% match</b> (" + d.reasons + ")</div></div>" +
                    '<div style="display:flex;gap:0.45rem;flex-shrink:0;">' +
                    '<a class="btn btn-outline btn-xs" href="/complaints/' + d.reference_code + '" target="_blank">View</a>' +
                    '<button type="button" class="btn btn-primary btn-xs js-dup-upvote" data-ref="' + d.reference_code + '">Upvote (' + d.upvote_count + ")</button>" +
                    "</div></div>"
                  );
                })
                .join("");

            dupBox.querySelectorAll(".js-dup-upvote").forEach(function (btn) {
              btn.addEventListener("click", function () {
                const ref = btn.dataset.ref;
                fetch("/complaints/" + ref + "/upvote", {
                  method: "POST",
                  headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": CivicFix.getCsrfToken(),
                    "X-Requested-With": "fetch",
                  },
                  body: JSON.stringify({}),
                })
                  .then(function (r) { return r.json(); })
                  .then(function (res) {
                    if (res.ok) {
                      btn.textContent = "Upvoted (" + res.upvote_count + ")";
                      btn.disabled = true;
                      CivicFix.toast("Upvoted " + ref + "! Priority recalculated.", "success");
                    } else {
                      CivicFix.toast(res.message || "Already upvoted.", "info");
                    }
                  });
              });
            });
          }
        })
        .catch(function () {});
    }

    function scheduleAnalyze() {
      clearTimeout(timer);
      timer = setTimeout(runAnalyze, 420);
    }

    [titleEl, descEl, addrEl].forEach(function (el) {
      if (el) el.addEventListener("input", scheduleAnalyze);
    });
    if (wardEl) wardEl.addEventListener("change", scheduleAnalyze);
  });
})();
