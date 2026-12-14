// Homepage band: a field of digits and symbols in flag white, green and red. A few cells change
// every moment, like a figure board updating. Decoration only (aria-hidden). With reduced
// motion the field is drawn once and stays still.
(function () {
  var field = document.querySelector('.figure-field');
  if (!field) return;
  var CHARS = '0123456789012345678901234567890%%€€+−.,';
  var COLORS = ['w', 'w', 'w', 'g', 'r', 'dim', 'dim', 'dim', 'dim', 'dim'];
  var cells = [];
  function pick(s) { return s[Math.floor(Math.random() * s.length)]; }
  function paint(c) { c.textContent = pick(CHARS); c.className = pick(COLORS); }
  function build() {
    var w = field.clientWidth, h = field.clientHeight;
    var size = parseFloat(getComputedStyle(field).fontSize) || 15;
    var cols = Math.max(4, Math.floor(w / (size * 1.5)) - 1);
    var rows = Math.max(3, Math.floor(h / (size * 1.45 + 2)) - 1);
    field.style.gridTemplateColumns = 'repeat(' + cols + ', 1.5em)';
    field.textContent = '';
    cells = [];
    var frag = document.createDocumentFragment();
    for (var i = 0; i < cols * rows; i++) {
      var c = document.createElement('span');
      paint(c);
      frag.appendChild(c);
      cells.push(c);
    }
    field.appendChild(frag);
  }
  build();
  var still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (still) return;
  var t;
  window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(build, 200); });
  setInterval(function () {
    if (document.hidden) return;
    var n = Math.max(2, Math.round(cells.length / 25));
    for (var i = 0; i < n; i++) paint(cells[Math.floor(Math.random() * cells.length)]);
  }, 140);
})();
