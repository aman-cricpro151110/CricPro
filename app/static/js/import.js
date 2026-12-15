(function () {
  "use strict";

  var input = document.getElementById("import-file");
  var label = document.querySelector("[data-file-name]");
  if (!input || !label) { return; }

  input.addEventListener("change", function () {
    var file = input.files && input.files[0];
    if (file) { label.textContent = file.name; }
  });
})();