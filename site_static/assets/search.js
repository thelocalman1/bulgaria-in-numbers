// Site search. The index (/search-index.json) is written when the site is built and lists every
// page, article and figure. Searching happens here in the browser; nothing is sent anywhere.
(function () {
  var form = document.querySelector('.search-form');
  if (!form) return;
  var input = document.getElementById('sq');
  var status = document.querySelector('.search-status');
  var list = document.querySelector('.search-results');
  var index = null;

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
    if (e.k === 'Figure') return e.d;
    if (e.d) return e.d;
    var x = e.x, lx = norm(x), at = lx.indexOf(words[0]);
    var from = Math.max(0, at - 60);
    return (from ? '…' : '') + x.slice(from, from + 200) + '…';
  }
  function run(q) {
    var words = norm(q).split(/[^a-z0-9%€.]+/).filter(function (w) { return w.length > 1; });
    list.innerHTML = '';
    if (!words.length) { status.textContent = ''; return; }
    var found = [];
    index.forEach(function (e) {
      var s = score(e, words);
      if (s) found.push({ e: e, s: s });
    });
    found.sort(function (a, b) { return b.s - a.s; });
    status.textContent = found.length ? found.length + (found.length === 1 ? ' result' : ' results') + ' for “' + q + '”'
      : 'Nothing found for “' + q + '”. Try another word, or browse the All numbers index.';
    list.innerHTML = found.slice(0, 30).map(function (f) {
      var e = f.e;
      var val = e.v ? '<span class="sr-value">' + esc(e.v) + '</span>' : '';
      return '<li><p class="sr-kind">' + esc(e.k) + (e.k === 'Figure' ? ' · ' + esc(e.h) : '') + '</p>' +
        '<a class="sr-title" href="' + esc(e.u) + '">' + esc(e.t) + '</a>' + val +
        '<p class="sr-text">' + esc(snippet(e, words)) + '</p></li>';
    }).join('');
  }
  function load(then) {
    if (index) return then();
    status.textContent = 'Loading…';
    fetch('/search-index.json', { cache: 'no-cache' }).then(function (r) { return r.json(); })
      .then(function (data) { index = data; then(); })
      .catch(function () { status.textContent = 'Search could not load. Please try again.'; });
  }
  var q = new URLSearchParams(location.search).get('q') || '';
  input.value = q;
  if (q) load(function () { run(q); }); else input.focus();
  var timer;
  input.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      load(function () { run(input.value); });
      history.replaceState(null, '', input.value ? '?q=' + encodeURIComponent(input.value) : location.pathname);
    }, 150);
  });
  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    load(function () { run(input.value); });
  });
})();
