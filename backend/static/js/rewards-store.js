(function () {
  var page = document.querySelector("[data-tab-panel]");
  if (!page) return;

  // --- Available / My requests tabs ---------------------------------------

  var tabButtons = document.querySelectorAll("[data-tab]");
  tabButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      tabButtons.forEach(function (b) {
        b.classList.remove("segmented__item--active");
        b.setAttribute("aria-selected", "false");
      });
      btn.classList.add("segmented__item--active");
      btn.setAttribute("aria-selected", "true");
      document.querySelectorAll("[data-tab-panel]").forEach(function (panel) {
        panel.classList.toggle("is-collapsed", panel.dataset.tabPanel !== btn.dataset.tab);
      });
    });
  });

  // --- Category chips -------------------------------------------------------

  var chips = document.querySelectorAll(".category-chip");
  var tiles = document.querySelectorAll(".store-tile[data-category]");
  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (c) {
        c.classList.remove("category-chip--active");
      });
      chip.classList.add("category-chip--active");
      var category = chip.dataset.category;
      tiles.forEach(function (tile) {
        var show = !category || tile.dataset.category === category;
        tile.style.display = show ? "" : "none";
      });
    });
  });

  // --- Redeem confirm dialog -------------------------------------------------

  var dialog = document.getElementById("redeem-dialog");
  if (!dialog) return;
  var confirmView = dialog.querySelector("[data-confirm-view]");
  var successView = dialog.querySelector("[data-success-view]");
  var errorEl = dialog.querySelector("[data-error]");
  var heroBalanceEl = document.getElementById("rewards-hero-balance");
  var activeForm = null;
  var activeCost = 0;
  var ptsLabel = dialog.dataset.ptsLabel || "pts";

  function currentBalance() {
    if (!heroBalanceEl) return 0;
    return parseInt(heroBalanceEl.textContent, 10) || 0;
  }

  document.querySelectorAll(".js-open-redeem").forEach(function (btn) {
    btn.addEventListener("click", function () {
      activeForm = btn.closest(".js-redeem-form");
      activeCost = parseInt(btn.dataset.cost, 10) || 0;
      dialog.querySelector('[data-field="name"]').textContent = btn.dataset.name;
      dialog.querySelector('[data-field="cost"]').textContent = activeCost + " " + ptsLabel;
      dialog.querySelector('[data-field="balance-after"]').textContent = Math.max(0, currentBalance() - activeCost) + " " + ptsLabel;
      errorEl.style.display = "none";
      confirmView.style.display = "";
      successView.style.display = "none";
      dialog.showModal();
    });
  });

  dialog.querySelectorAll("[data-cancel], [data-close]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      dialog.close();
    });
  });

  dialog.addEventListener("click", function (e) {
    // Clicking the backdrop (the native ::backdrop pseudo-element isn't a
    // real child, so a click that lands directly on the <dialog> element
    // itself — not any of its content — means it hit the backdrop area).
    if (e.target === dialog) dialog.close();
  });

  dialog.querySelector("[data-confirm]").addEventListener("click", function () {
    if (!activeForm) return;
    var confirmBtn = dialog.querySelector("[data-confirm]");
    confirmBtn.disabled = true;
    confirmBtn.classList.add("store-btn--loading");
    fetch(activeForm.action, {
      method: "POST",
      headers: { "X-Requested-With": "XMLHttpRequest" },
      body: new FormData(activeForm),
    })
      .then(function (res) {
        return res.json().then(function (data) {
          return { ok: res.ok, data: data };
        });
      })
      .then(function (result) {
        confirmBtn.disabled = false;
        confirmBtn.classList.remove("store-btn--loading");
        if (!result.data.ok) {
          errorEl.textContent = result.data.error || "Something went wrong.";
          errorEl.style.display = "";
          return;
        }
        confirmView.style.display = "none";
        successView.style.display = "";
        if (heroBalanceEl) {
          var unit = heroBalanceEl.textContent.replace(/[0-9,]+/, "").trim();
          heroBalanceEl.textContent = result.data.balance + " " + unit;
        }
        var tile = activeForm.closest(".store-tile");
        if (tile) {
          var badge = tile.querySelector("[data-pending-badge]");
          if (badge) badge.style.display = "";
          var actionArea = tile.querySelector("[data-action-area]");
          if (actionArea) {
            actionArea.innerHTML =
              '<button type="button" class="store-btn store-btn--lg store-btn--secondary" disabled>' + dialog.dataset.pendingLabel + "</button>";
          }
        }
      })
      .catch(function () {
        confirmBtn.disabled = false;
        confirmBtn.classList.remove("store-btn--loading");
        errorEl.textContent = "Network error — please try again.";
        errorEl.style.display = "";
      });
  });
})();
