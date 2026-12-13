(function () {
  "use strict";

  // Show / hide password
  document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
    var input = document.getElementById(btn.getAttribute("data-toggle-password"));
    if (!input) { return; }
    btn.addEventListener("click", function () {
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.classList.toggle("is-visible", show);
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
  });

  // Password strength meter
  var meter = document.querySelector("[data-strength-meter]");
  if (meter) {
    var pwInput = document.getElementById(meter.getAttribute("data-strength-meter"));
    var label = meter.querySelector(".meter-label");
    var defaultText = label.textContent;
    var words = ["Too short", "Weak", "Fair", "Good", "Strong"];

    var score = function (pw) {
      if (pw.length < 8) { return 0; }
      var classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter(function (re) {
        return re.test(pw);
      }).length;
      var s = 1;
      if (pw.length >= 12) { s += 1; }
      if (classes >= 3) { s += 1; }
      if (classes === 4 && pw.length >= 10) { s += 1; }
      return Math.min(s, 4);
    };

    if (pwInput) {
      pwInput.addEventListener("input", function () {
        if (!pwInput.value) {
          meter.setAttribute("data-level", "0");
          label.textContent = defaultText;
          return;
        }
        var level = score(pwInput.value);
        meter.setAttribute("data-level", String(level));
        label.textContent = words[level];
      });
    }
  }

  // Confirm-password match hint
  var confirmInput = document.querySelector("[data-match-with]");
  if (confirmInput) {
    var source = document.getElementById(confirmInput.getAttribute("data-match-with"));
    var hint = document.querySelector("[data-match-hint]");
    var check = function () {
      if (!hint || !source) { return; }
      if (!confirmInput.value) { hint.hidden = true; return; }
      var ok = confirmInput.value === source.value;
      hint.hidden = false;
      hint.textContent = ok ? "Passwords match" : "Passwords do not match yet";
      hint.classList.toggle("is-ok", ok);
      hint.classList.toggle("is-bad", !ok);
    };
    confirmInput.addEventListener("input", check);
    if (source) { source.addEventListener("input", check); }
  }
})();