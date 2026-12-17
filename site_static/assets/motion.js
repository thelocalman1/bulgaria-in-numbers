// Entrance motion for indicator pages, shared by every page.
// - Headline figures (.num) count up from zero to the value already written in the HTML.
// - Chart lines (.chart .line) draw from left to right, then end dots and labels fade in.
// - Split bars (.diverging) grow out from their zero line.
// Both start when the element scrolls into view, and each runs once.
// The page boot script adds .motion-ok to <html> only when the reader has not asked for
// reduced motion and the browser supports IntersectionObserver. Without JavaScript, or with
// reduced motion, nothing moves and every number is the final value from the HTML.
(function () {
  var root = document.documentElement;
  window.binMotion = true;
  if (!root.classList.contains("motion-ok")) return;

  var COUNT_MS = 900;
  // Matches the first number in the text: optional minus (ASCII or U+2212), digits with
  // optional thousands commas, optional decimals. Everything around it (€, %, words) is kept.
  var NUM_RE = /([-−]?)(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?/;

  function ease(t) { return 1 - Math.pow(1 - t, 3); }

  function countUp(el) {
    var text = el.textContent;
    var m = text.match(NUM_RE);
    if (!m) { el.classList.add("shown"); return; }
    var minus = m[1], decimals = m[3] ? m[3].length : 0, commas = m[2].indexOf(",") > -1;
    var target = parseFloat(m[2].replace(/,/g, "") + (m[3] ? "." + m[3] : ""));
    var before = text.slice(0, m.index), after = text.slice(m.index + m[0].length);
    function render(v) {
      var s = v.toFixed(decimals);
      if (commas) s = Number(s).toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
      el.textContent = before + (minus && v > 0 ? minus : "") + s + after;
    }
    var start = null;
    function frame(now) {
      if (start === null) start = now;
      var t = Math.min(1, (now - start) / COUNT_MS);
      if (t < 1) { render(target * ease(t)); requestAnimationFrame(frame); }
      else el.textContent = text; // finish on the exact text from the HTML
    }
    el.setAttribute("aria-label", text);
    render(0);
    el.classList.add("shown");
    requestAnimationFrame(frame);
    setTimeout(function () { el.textContent = text; el.removeAttribute("aria-label"); }, COUNT_MS + 200);
  }

  function draw(svg) { svg.classList.add("drawn"); }

  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      io.unobserve(e.target);
      if (e.target.tagName.toLowerCase() === "svg" || e.target.classList.contains("diverging")) draw(e.target);
      else countUp(e.target);
    });
  }, { threshold: 0.35 });

  document.querySelectorAll(".num").forEach(function (el) { io.observe(el); });
  document.querySelectorAll("svg.chart, .diverging").forEach(function (el) { io.observe(el); });
})();
