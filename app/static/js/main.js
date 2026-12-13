// Mobile sidebar: open, close, and Escape key.
(function () {
  "use strict";
  const body = document.body;

  function setOpen(open) {
    body.classList.toggle("sidebar-open", open);
  }

  document.querySelectorAll("[data-sidebar-open]").forEach(function (el) {
    el.addEventListener("click", function () { setOpen(true); });
  });
  document.querySelectorAll("[data-sidebar-close]").forEach(function (el) {
    el.addEventListener("click", function () { setOpen(false); });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { setOpen(false); }
  });

  // Flash messages fade out after a few seconds.
  document.querySelectorAll(".flash-success, .flash-info").forEach(function (el) {
    setTimeout(function () { el.classList.add("is-hidden"); }, 5000);
  });
})();