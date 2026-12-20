// Site search. The index (/search-index.json) is written when the site is built and lists every
// page, article and figure. Searching happens here in the browser; nothing is sent anywhere.
// Two places use it: the magnifying glass in the header (a box under the header, results as you
// type) and the /search/ page (the fallback without JavaScript, and "see all results").
(function () {
  var index = null, loading = [];

  function norm(s) { return (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  // A word matches the start of a word in the text, so "wage" finds "wages" but "age" does not.
  function hits(text, w) {
    var i = text.indexOf(w);
    while (i >= 0) {
      if (i === 0 || /[^a-z0-9]/.test(text.charAt(i - 1))) return true;
      i = text.indexOf(w, i + 1);
    }
    return false;
  }
  function score(e, words) {
    var t = norm(e.t), d = norm(e.d), h = norm(e.h), x = norm(e.x), total = 0;
    for (var i = 0; i < words.length; i++) {
      var w = words[i], s = 0;
      if (hits(t, w)) s += 10;
      if (hits(d, w)) s += 4;
      if (hits(h, w)) s += 3;
      if (hits(x, w)) s += 1;
      if (!s) return 0;
      total += s;
    }
    if (e.k === 'Topic') total += 2;
    if (e.k === 'Figure') total += 1;
    return total;
  }
  function snippet(e, words) {
    if (e.d) return e.d;
    var x = e.x, at = norm(x).indexOf(words[0]), from = Math.max(0, at - 60);
    return (from ? '…' : '') + x.slice(from, from + 200) + '…';
  }
  function load(then, status) {
    if (index) return then();
    loading.push(then);
    if (loading.length > 1) return;
    if (status) status.textContent = 'Loading…';
    fetch('/search-index.json', { cache: 'no-cache' }).then(function (r) { return r.json(); })
      .then(function (data) { index = data; var l = loading; loading = []; l.forEach(function (f) { f(); }); })
      .catch(function () { loading = []; if (status) status.textContent = 'Search could not load. Please try again.'; });
  }

  // Wires one search box. max: how many results to show (the rest via a link to /search/).
  function attach(input, status, list, max, onUrl) {
    function run() {
      var q = input.value.trim();
      var words = norm(q).split(/[^a-z0-9%€.]+/).filter(function (w) { return w.length > 1; });
      list.innerHTML = '';
      if (!words.length) { status.textContent = ''; return; }
      var found = [];
      index.forEach(function (e) { var s = score(e, words); if (s) found.push({ e: e, s: s }); });
      found.sort(function (a, b) { return b.s - a.s; });
      status.textContent = found.length
        ? found.length + (found.length === 1 ? ' result' : ' results') + ' for “' + q + '”'
        : 'Nothing found for “' + q + '”. Try another word, or browse the All numbers index.';
      var html = found.slice(0, max).map(function (f) {
        var e = f.e, val = e.v ? '<span class="sr-value">' + esc(e.v) + '</span>' : '';
        return '<li><p class="sr-kind">' + esc(e.k) + (e.k === 'Figure' ? ' · ' + esc(e.h) : '') + '</p>' +
          '<a class="sr-title" href="' + esc(e.u) + '">' + esc(e.t) + '</a>' + val +
          '<p class="sr-text">' + esc(snippet(e, words)) + '</p></li>';
      }).join('');
      if (found.length > max) {
        html += '<li class="sr-all"><a href="/search/?q=' + encodeURIComponent(q) + '">See all ' + found.length +
          ' results</a></li>';
      }
      list.innerHTML = html;
    }
    var timer;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () { load(run, status); if (onUrl) onUrl(input.value); }, 120);
    });
    input.form.addEventListener('submit', function (ev) { ev.preventDefault(); load(run, status); });
    return run;
  }

  // The /search/ page.
  var pageInput = document.getElementById('sq');
  if (pageInput) {
    var runPage = attach(pageInput, document.querySelector('main .search-status'),
      document.querySelector('main .search-results'), 50, function (v) {
        history.replaceState(null, '', v ? '?q=' + encodeURIComponent(v) : location.pathname);
      });
    var q = new URLSearchParams(location.search).get('q') || '';
    pageInput.value = q;
    if (q) load(runPage, document.querySelector('main .search-status')); else pageInput.focus();
  }

  // The header magnifying glass.
  var btn = document.querySelector('.site-head .search-btn');
  var panel = document.getElementById('hsearch-panel');
  if (!btn || !panel) return;
  var hInput = document.getElementById('hq');
  attach(hInput, panel.querySelector('.search-status'), panel.querySelector('.search-results'), 8);
  function setOpen(open) {
    panel.hidden = !open;
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      // Close any open topic menu so the two panels never overlap.
      [].forEach.call(document.querySelectorAll('.site-head .menu-btn[aria-expanded="true"]'), function (b) {
        if (b !== btn) b.setAttribute('aria-expanded', 'false');
      });
      hInput.focus();
      load(function () {}, null);
    }
  }
  btn.addEventListener('click', function (ev) {
    ev.preventDefault();
    ev.stopPropagation();
    setOpen(panel.hidden);
  });
  document.addEventListener('click', function (ev) {
    if (!panel.hidden && ev.target.closest && !ev.target.closest('.hsearch')) setOpen(false);
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape' && !panel.hidden) { setOpen(false); btn.focus(); }
    // "/" opens search from anywhere except while typing.
    if (ev.key === '/' && panel.hidden && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) {
      ev.preventDefault();
      setOpen(true);
    }
  });
})();
