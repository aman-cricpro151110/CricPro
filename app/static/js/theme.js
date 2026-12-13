(function () {
  "use strict";
  var KEY = "cricpro-theme";
  var theme = null;
  try { theme = localStorage.getItem(KEY); } catch (e) { /* storage blocked */ }
  if (theme !== "dark" && theme !== "light") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark" : "light";
  }
  var root = document.documentElement;
  root.setAttribute("data-theme", theme);
  root.classList.add("js");
})();