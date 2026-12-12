// Spam check for the contact and newsletter forms: record when the page was opened, so the
// server can drop forms sent faster than a person could fill them in.
(function () {
  var t = Math.floor(Date.now() / 1000);
  document.querySelectorAll('form input[name="t"]').forEach(function (el) {
    if (!el.value) el.value = t;
  });
})();
