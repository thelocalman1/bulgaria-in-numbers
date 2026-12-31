// Shorter pages: long tables show their first 10 rows and a long "Source and method" box its
// first part, each with a button that opens the rest. Everything stays in the HTML, so without
// JavaScript nothing is hidden. Rows marked as Bulgaria ("me") or as a total always show.
(function () {
  var KEEP = 10, MIN = 15, BOX = 420, BOX_MIN = 700;
  function button(text, after) {
    var p = document.createElement('p');
    p.className = 'fold-row';
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'fold-btn';
    b.textContent = text;
    b.setAttribute('aria-expanded', 'false');
    p.appendChild(b);
    after.parentNode.insertBefore(p, after.nextSibling);
    return b;
  }
  // The table on /all-numbers/ has its own "show more" button (all-numbers.js).
  [].forEach.call(document.querySelectorAll('main .table-wrap table'), function (t) {
    if (document.getElementById('an-q') || t.tBodies.length !== 1) return;
    var rows = [].slice.call(t.tBodies[0].rows);
    if (rows.length < MIN) return;
    var rest = rows.slice(KEEP).filter(function (r) { return !/(^| )(me|total)( |$)/.test(r.className); });
    var all = 'Show all ' + rows.length + ' rows';
    var b = button(all, t.closest('.table-wrap'));
    function set(open) {
      rest.forEach(function (r) { r.hidden = !open; });
      b.textContent = open ? 'Show fewer rows' : all;
      b.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    b.addEventListener('click', function () {
      var open = b.getAttribute('aria-expanded') !== 'true';
      set(open);
      // Closing removes the rows above the button, so bring the table back into view.
      if (!open) t.scrollIntoView({ block: 'start' });
    });
    set(false);
  });
  [].forEach.call(document.querySelectorAll('main .block.source'), function (s) {
    if (s.offsetHeight < BOX_MIN) return;
    var box = document.createElement('div');
    box.className = 'fold-box closed';
    while (s.firstChild) box.appendChild(s.firstChild);
    s.appendChild(box);
    var b = button('Show all sources and notes', box);
    function open() {
      box.classList.remove('closed');
      b.parentNode.hidden = true;
    }
    b.addEventListener('click', open);
    // Keyboard users and links into the box must not land on something cut off.
    box.addEventListener('focusin', function (ev) {
      if (ev.target.getBoundingClientRect().bottom > box.getBoundingClientRect().top + BOX - 60) open();
    });
    function hash() {
      var el = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
      if (el && box.contains(el)) { open(); el.scrollIntoView(); }
    }
    window.addEventListener('hashchange', hash);
    hash();
  });
})();
