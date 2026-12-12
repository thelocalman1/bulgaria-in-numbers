// Light/dark toggle. Without a saved choice the page follows the system setting;
// a click saves the opposite of what is showing now.
(function () {
  var root = document.documentElement;
  var btn = document.querySelector(".theme-toggle");
  if (!btn) return;
  var media = window.matchMedia("(prefers-color-scheme: dark)");
  function current() { return root.dataset.theme || (media.matches ? "dark" : "light"); }
  function sync() {
    var dark = current() === "dark";
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
    document.querySelectorAll('meta[name="theme-color"]').forEach(function (m) {
      if (root.dataset.theme) m.setAttribute("content", dark ? "#141416" : "#FAFAF7");
    });
  }
  btn.addEventListener("click", function () {
    var next = current() === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
    sync();
  });
  media.addEventListener && media.addEventListener("change", sync);
  sync();
})();
