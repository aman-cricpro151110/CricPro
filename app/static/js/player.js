(function () {
  "use strict";

  var dialog = document.getElementById("confirm-dialog");
  var canDialog = !!dialog && typeof dialog.showModal === "function";
  var pending = null;

  function selectedCount() {
    return document.querySelectorAll("[data-select-row]:checked").length;
  }

  function submitFrom(button) {
    var form = button.form;
    if (!form) { return; }
    if (typeof form.requestSubmit === "function") { form.requestSubmit(button); }
    else { form.submit(); }
  }

  // ---------- Confirm dialog ----------
  if (canDialog) {
    var titleEl = dialog.querySelector("[data-confirm-title]");
    var textEl = dialog.querySelector("[data-confirm-text]");
    var okEl = dialog.querySelector("[data-confirm-ok]");

    dialog.addEventListener("close", function () {
      var button = pending;
      pending = null;
      if (button && dialog.returnValue === "ok") { submitFrom(button); }
    });
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) { dialog.close("cancel"); }  // click on the backdrop
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-confirm], [data-confirm-template]");
    if (!button) { return; }
    event.preventDefault();

    var text = button.getAttribute("data-confirm");
    if (!text) {
      var n = selectedCount();
      text = (button.getAttribute("data-confirm-template") || "Are you sure?")
        .replace("{n}", n + (n === 1 ? " player" : " players"));
    }

    if (!canDialog) {
      if (window.confirm(text)) { submitFrom(button); }
      return;
    }
    titleEl.textContent = button.getAttribute("data-confirm-title") || "Are you sure?";
    textEl.textContent = text;
    okEl.textContent = button.getAttribute("data-confirm-label") || "Confirm";
    pending = button;
    dialog.returnValue = "";
    dialog.showModal();
  });

  // ---------- Selection and the bottom action bar ----------
  var table = document.querySelector("[data-select-table]");
  if (table) {
    var headBox = table.querySelector("[data-select-all]");
    var boxes = Array.prototype.slice.call(table.querySelectorAll("[data-select-row]"));
    var bar = document.querySelector("[data-selbar]");
    var countEl = bar.querySelector("[data-sel-count]");
    var toggleBtn = bar.querySelector("[data-sel-toggle]");
    var toggleText = bar.querySelector("[data-sel-toggle-text]");
    var clearBtn = bar.querySelector("[data-sel-clear]");
    var lastIndex = -1;

    var refresh = function () {
      var checked = boxes.filter(function (b) { return b.checked; }).length;
      var all = boxes.length > 0 && checked === boxes.length;
      bar.classList.toggle("is-open", checked > 0);
      bar.setAttribute("aria-hidden", checked > 0 ? "false" : "true");
      document.body.classList.toggle("has-selection", checked > 0);
      countEl.textContent = String(checked);
      toggleText.textContent = all ? "Deselect all" : "Select all";
      headBox.checked = all;
      headBox.indeterminate = checked > 0 && !all;
      boxes.forEach(function (b) { b.closest("tr").classList.toggle("is-selected", b.checked); });
    };

    var setAll = function (value) {
      boxes.forEach(function (b) { b.checked = value; });
      refresh();
    };

    headBox.addEventListener("change", function () { setAll(headBox.checked); });
    toggleBtn.addEventListener("click", function () {
      var all = boxes.every(function (b) { return b.checked; });
      setAll(!all);
    });
    clearBtn.addEventListener("click", function () { setAll(false); });

    boxes.forEach(function (box, index) {
      box.addEventListener("click", function (event) {
        if (event.shiftKey && lastIndex > -1) {  // shift-click selects a range
          var from = Math.min(lastIndex, index);
          var to = Math.max(lastIndex, index);
          for (var i = from; i <= to; i += 1) { boxes[i].checked = box.checked; }
        }
        lastIndex = index;
      });
      box.addEventListener("change", refresh);
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && selectedCount() > 0 && !(dialog && dialog.open)) {
        setAll(false);
      }
    });
    window.addEventListener("pageshow", refresh);

    // Clicking anywhere on a row opens the profile (except on controls).
    table.addEventListener("click", function (event) {
      if (event.target.closest("a, button, input, label, .col-check, .col-actions")) { return; }
      var row = event.target.closest("tr[data-href]");
      if (row) { window.location.href = row.getAttribute("data-href"); }
    });

    refresh();
  }

  // ---------- Add / edit form: live preview and adaptive bowling ----------
  var form = document.querySelector(".player-form");
  if (form) {
    var AVATAR = { batter: "av-1", bowler: "av-3", all_rounder: "av-0", wicketkeeper: "av-2" };
    var pick = function (sel) { return document.querySelector(sel); };
    var pv = {
      avatar: pick("[data-pv-avatar]"), name: pick("[data-pv-name]"), nick: pick("[data-pv-nick]"),
      role: pick("[data-pv-role]"), batting: pick("[data-pv-batting]"),
      bowling: pick("[data-pv-bowling]"), age: pick("[data-pv-age]")
    };
    var requirement = pick("[data-bowling-requirement]");
    var styleGroup = pick("[data-style-group]");
    var styleInputs = form.querySelectorAll("input[name='bowling_style']");

    var checked = function (name) {
      return form.querySelector("input[name='" + name + "']:checked");
    };
    var valueOf = function (name) { var el = checked(name); return el ? el.value : ""; };
    var labelOf = function (name) {
      var el = checked(name);
      return el ? el.getAttribute("data-label") : "";
    };
    var initials = function (text) {
      var parts = text.trim().split(/\s+/).filter(Boolean);
      if (parts.length === 0) { return "?"; }
      if (parts.length === 1) { return parts[0].slice(0, 2).toUpperCase(); }
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    };
    var ageFrom = function (value) {
      if (!value) { return "-"; }
      var born = new Date(value + "T00:00:00");
      if (isNaN(born.getTime())) { return "-"; }
      var now = new Date();
      var age = now.getFullYear() - born.getFullYear();
      var months = now.getMonth() - born.getMonth();
      if (months < 0 || (months === 0 && now.getDate() < born.getDate())) { age -= 1; }
      return age >= 0 && age < 120 ? String(age) : "-";
    };

    var syncBowling = function () {
      var noArm = valueOf("bowling_arm") === "none";
      styleInputs.forEach(function (input) {
        input.disabled = noArm;
        if (noArm) { input.checked = false; }
      });
      if (styleGroup) { styleGroup.classList.toggle("is-disabled", noArm); }
      var role = valueOf("role");
      var needed = role === "bowler" || role === "all_rounder";
      requirement.textContent = needed ? "Required for this role" : "Optional";
      requirement.classList.toggle("is-required", needed);
    };

    var render = function () {
      var fullName = form.elements.full_name.value;
      var nickname = form.elements.nickname.value.trim();
      var role = valueOf("role");

      pv.name.textContent = fullName.trim() || "New player";
      pv.avatar.textContent = initials(fullName);
      pv.avatar.className = "avatar-sq avatar-xl " + (AVATAR[role] || "av-1");
      pv.nick.hidden = !nickname;
      pv.nick.textContent = nickname ? "\u201C" + nickname + "\u201D" : "";
      pv.role.className = "badge badge-" + (role || "batter");
      pv.role.textContent = labelOf("role") || "Role";
      pv.batting.textContent = labelOf("batting_hand") || "-";

      var arm = valueOf("bowling_arm");
      var style = labelOf("bowling_style");
      pv.bowling.textContent = arm === "none" || !arm
        ? "Does not bowl"
        : (labelOf("bowling_arm") + (style ? " " + style : ""));
      pv.age.textContent = ageFrom(form.elements.date_of_birth.value);
    };

    var notes = form.querySelector("[data-counter-source]");
    var counter = form.querySelector("[data-counter]");
    var count = function () {
      if (notes && counter) { counter.textContent = String(notes.value.length); }
    };

    form.addEventListener("change", function () { syncBowling(); render(); });
    form.addEventListener("input", function () { render(); count(); });
    syncBowling();
    render();
    count();
  }
})();