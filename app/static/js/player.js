(function () {
  "use strict";

  // ---------- Confirm dialog (replaces the browser's confirm box) ----------
  var dialog = document.getElementById("confirm-dialog");
  var pending = null;

  if (dialog) {
    var titleEl = dialog.querySelector("[data-confirm-title]");
    var textEl = dialog.querySelector("[data-confirm-text]");
    var okEl = dialog.querySelector("[data-confirm-ok]");

    dialog.addEventListener("close", function () {
      var button = pending;
      pending = null;
      if (button && dialog.returnValue === "ok" && button.form) {
        button.form.requestSubmit(button);
      }
    });
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) { dialog.close("cancel"); }
    });

    document.addEventListener("click", function (event) {
      var button = event.target.closest("[data-confirm], [data-confirm-template]");
      if (!button) { return; }
      event.preventDefault();

      var count = button.form
        ? button.form.querySelectorAll("[data-select-row]:checked").length : 0;
      var text = button.getAttribute("data-confirm") ||
        (button.getAttribute("data-confirm-template") || "").replace("{n}", String(count));

      if (typeof dialog.showModal !== "function") {
        if (window.confirm(text) && button.form) { button.form.requestSubmit(button); }
        return;
      }
      titleEl.textContent = button.getAttribute("data-confirm-title") || "Are you sure?";
      textEl.textContent = text;
      okEl.textContent = button.getAttribute("data-confirm-label") || "Confirm";
      pending = button;
      dialog.returnValue = "";
      dialog.showModal();
    });
  }

  // ---------- Row selection and bulk bar ----------
  var table = document.querySelector("[data-select-table]");
  if (table) {
    var selectAll = table.querySelector("[data-select-all]");
    var boxes = Array.prototype.slice.call(table.querySelectorAll("[data-select-row]"));
    var bar = document.querySelector("[data-bulk-bar]");
    var counter = bar.querySelector("[data-bulk-count]");
    var clearBtn = bar.querySelector("[data-bulk-clear]");

    var refresh = function () {
      var checked = boxes.filter(function (b) { return b.checked; }).length;
      bar.hidden = checked === 0;
      counter.textContent = checked + (checked === 1 ? " player" : " players") + " selected";
      selectAll.checked = checked > 0 && checked === boxes.length;
      selectAll.indeterminate = checked > 0 && checked < boxes.length;
      boxes.forEach(function (b) { b.closest("tr").classList.toggle("is-selected", b.checked); });
    };

    selectAll.addEventListener("change", function () {
      boxes.forEach(function (b) { b.checked = selectAll.checked; });
      refresh();
    });
    boxes.forEach(function (b) { b.addEventListener("change", refresh); });
    clearBtn.addEventListener("click", function () {
      boxes.forEach(function (b) { b.checked = false; });
      refresh();
    });
    refresh();

    // Clicking anywhere on a row opens the profile (except on controls).
    table.addEventListener("click", function (event) {
      if (event.target.closest("a, button, input, label, .col-check, .col-actions")) { return; }
      var row = event.target.closest("tr[data-href]");
      if (row) { window.location.href = row.getAttribute("data-href"); }
    });
  }

  // ---------- Player form: bowling fields adapt to the role ----------
  var styleSelect = document.querySelector("[data-style-select]");
  if (styleSelect) {
    var requirement = document.querySelector("[data-bowling-requirement]");
    var checkedValue = function (name) {
      var el = document.querySelector("input[name='" + name + "']:checked");
      return el ? el.value : "";
    };
    var syncBowling = function () {
      var noArm = checkedValue("bowling_arm") === "none";
      styleSelect.disabled = noArm;
      if (noArm) { styleSelect.value = "none"; }
      var role = checkedValue("role");
      var needed = role === "bowler" || role === "all_rounder";
      requirement.textContent = needed ? "Required for this role" : "Optional";
      requirement.classList.toggle("is-required", needed);
    };
    document.querySelectorAll("input[name='role'], input[name='bowling_arm']").forEach(function (el) {
      el.addEventListener("change", syncBowling);
    });
    syncBowling();
  }
})();