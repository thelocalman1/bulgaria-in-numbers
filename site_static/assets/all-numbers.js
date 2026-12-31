// "All numbers" page: filter the table by words typed and by topic. Every row stays in the
// HTML, so without JavaScript the whole table shows. With it, 25 matching rows show at a time.
(function () {
  var input = document.getElementById('an-q');
  if (!input) return;
  var rows = [].slice.call(document.querySelectorAll('table.all-numbers tbody tr'));
  var chips = [].slice.call(document.querySelectorAll('.an-chip'));
  var count = document.getElementById('an-n');
  var none = document.querySelector('.an-none');
  var more = document.querySelector('.an-more');
  var STEP = 25;
  var limit = STEP;
  var topic = '';
  var texts = rows.map(function (r) { return r.textContent.toLowerCase(); });
  function apply() {
    var words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    var n = 0;
    rows.forEach(function (r, i) {
      var ok = (!topic || r.getAttribute('data-topic') === topic) &&
        words.every(function (w) { return texts[i].indexOf(w) >= 0; });
      if (ok) n++;
      r.hidden = !ok || n > limit;
    });
    count.textContent = n;
    none.hidden = n > 0;
    more.hidden = n <= limit;
    if (n > limit) more.firstChild.textContent = 'Show ' + Math.min(STEP, n - limit) + ' more of ' + n;
  }
  function setTopic(t) {
    topic = t;
    limit = STEP;
    chips.forEach(function (c) { c.setAttribute('aria-pressed', c.getAttribute('data-topic') === t ? 'true' : 'false'); });
    apply();
  }
  input.addEventListener('input', function () { limit = STEP; apply(); });
  more.firstChild.addEventListener('click', function () { limit += STEP; apply(); });
  chips.forEach(function (c) {
    c.addEventListener('click', function () {
      var t = c.getAttribute('data-topic');
      setTopic(t);
      history.replaceState(null, '', t ? '#' + t : location.pathname);
    });
  });
  // /all-numbers/#prices opens with one topic picked.
  var h = location.hash.slice(1);
  if (h && chips.some(function (c) { return c.getAttribute('data-topic') === h; })) setTopic(h);
  else apply();
})();
