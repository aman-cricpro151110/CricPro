(function () {
  "use strict";
  var body = document.body;

  // Mobile sidebar
  function setOpen(open) { body.classList.toggle("sidebar-open", open); }
  document.querySelectorAll("[data-sidebar-open]").forEach(function (el) {
    el.addEventListener("click", function () { setOpen(true); });
  });
  document.querySelectorAll("[data-sidebar-close]").forEach(function (el) {
    el.addEventListener("click", function () { setOpen(false); });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { setOpen(false); }
  });

  // Dark / light toggle
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var root = document.documentElement;
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("cricpro-theme", next); } catch (e) { /* ignore */ }
    });
  });

  // Dropdowns that apply immediately when changed
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () {
      if (el.form) { el.form.submit(); }
    });
  });

  // Flash messages fade out
  document.querySelectorAll(".flash-success, .flash-info").forEach(function (el) {
    setTimeout(function () { el.classList.add("is-hidden"); }, 5000);
  });
})();