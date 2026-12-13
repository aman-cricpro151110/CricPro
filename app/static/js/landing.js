(function () {
  "use strict";

  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- Card stack ----------
  var stack = document.querySelector("[data-card-stack]");
  if (stack) {
    var cards = Array.prototype.slice.call(stack.querySelectorAll(".stack-card"));
    var dots = document.querySelectorAll(".stack-dots span");
    var total = cards.length;
    var offset = 0;
    var busy = false;
    var timer = null;

    var layout = function () {
      cards.forEach(function (card, i) {
        var pos = (i - offset + total) % total;
        card.setAttribute("data-pos", String(pos));
        card.setAttribute("aria-hidden", pos === 0 ? "false" : "true");
      });
      dots.forEach(function (dot, i) { dot.classList.toggle("is-active", i === offset); });
    };

    var next = function () {
      if (busy) { return; }
      busy = true;
      var top = cards[offset];
      top.classList.add("is-leaving");
      window.setTimeout(function () {
        // Move the card to the back of the pile without animating, then fade it in.
        top.classList.add("no-anim", "is-entering");
        top.classList.remove("is-leaving");
        offset = (offset + 1) % total;
        layout();
        void top.offsetWidth; // force reflow
        top.classList.remove("no-anim", "is-entering");
        busy = false;
      }, reduce ? 0 : 420);
    };

    var stop = function () {
      if (timer) { window.clearInterval(timer); timer = null; }
    };
    var start = function () {
      stop();
      if (!reduce) { timer = window.setInterval(next, 6000); }
    };

    stack.addEventListener("click", next);
    stack.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " " || event.key === "ArrowRight") {
        event.preventDefault();
        next();
      }
    });
    stack.addEventListener("mouseenter", stop);
    stack.addEventListener("mouseleave", start);
    stack.addEventListener("focus", stop);
    stack.addEventListener("blur", start);
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) { stop(); } else { start(); }
    });

    layout();
    start();
  }

  // ---------- Reveal on scroll ----------
  var items = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.15 });
    items.forEach(function (el) { observer.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add("is-visible"); });
  }
})();