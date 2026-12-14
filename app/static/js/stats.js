(function () {
  "use strict";

  var bar = document.querySelector("[data-stat-tabs]");
  if (!bar) { return; }

  var tabs = Array.prototype.slice.call(bar.querySelectorAll("[data-tab]"));
  var panels = Array.prototype.slice.call(document.querySelectorAll("[data-panel]"));
  var names = tabs.map(function (tab) { return tab.getAttribute("data-tab"); });

  function show(name, focus) {
    tabs.forEach(function (tab) {
      var on = tab.getAttribute("data-tab") === name;
      tab.classList.toggle("is-active", on);
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      if (on && focus) { tab.focus(); }
    });
    panels.forEach(function (panel) {
      panel.hidden = panel.getAttribute("data-panel") !== name;
    });
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, "", "#" + name);
    }
  }

  tabs.forEach(function (tab, index) {
    tab.addEventListener("click", function () { show(names[index], false); });
    tab.addEventListener("keydown", function (event) {
      var step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
      if (step === 0) { return; }
      event.preventDefault();
      show(names[(index + step + names.length) % names.length], true);
    });
  });

  // Without JavaScript the tab bar stays hidden and all three tables are shown.
  bar.hidden = false;
  var start = window.location.hash.replace("#", "");
  show(names.indexOf(start) > -1 ? start : names[0], false);
})();