// Picks the next social post on /my-images/. The list comes from scripts/post_plan.py, and what was
// posted from the page itself (?state=1). plan() has no side effects, so tests can run it in Node.
(function () {
  var DAY = 864e5, PAGE_REST = 30, FIGURE_REST = 14, PICTURE_REST = 180, SKIP_REST = 14;
  function gap(a, b) { return Math.round((Date.parse(b) - Date.parse(a)) / DAY); }
  function plus(day, n) { return new Date(Date.parse(day) + n * DAY).toISOString().slice(0, 10); }
  function weekend(day) { var d = new Date(day + 'T00:00Z').getUTCDay(); return d === 0 || d === 6; }

  function pick(data, log, day) {
    var done = log.filter(function (x) { return x.did === 'done' && x.day <= day; }).sort(function (a, b) { return a.day < b.day ? -1 : a.day > b.day ? 1 : 0; });
    var last = done[done.length - 1];
    function used(x) {
      return log.some(function (l) {
        if (l.id === x.id) return l.did === 'done' ? gap(l.day, day) < PICTURE_REST : gap(l.day, day) < SKIP_REST;
        if (x.tier < 2) return false;                         // articles and big figures always count as new
        if (l.did !== 'done') return x.tier === 4 && l.path === x.path && gap(l.day, day) < SKIP_REST;
        if (x.tier === 2) return l.path === x.path && gap(l.day, day) < FIGURE_REST;
        return l.slug === x.slug && gap(l.day, day) < PICTURE_REST || l.path === x.path && gap(l.day, day) < PAGE_REST;
      });
    }
    function soon(x) {                                        // wait for the new figure instead
      return x.tier === 4 && data.ahead.some(function (a) { return a.path === x.path && a.day > day && gap(day, a.day) <= 3; });
    }
    var open = data.items.filter(function (x) {
      return (!x.from || x.from <= day) && (!x.until || x.until >= day) && !used(x) && !soon(x);
    });
    function same(x) { return x.tier === 4 && last && last.topic && last.topic === x.topic ? 1 : 0; }
    open.sort(function (a, b) {
      return a.tier - b.tier || same(a) - same(b) || (a.tier < 4 ? (b.from > a.from ? 1 : b.from < a.from ? -1 : 0) : 0) || b.score - a.score || (a.id < b.id ? -1 : 1);
    });
    return open[0] || null;
  }

  // The next five weekdays, as they look now.
  function week(data, log, day) {
    var out = [], sim = log.slice();
    for (var n = 1; out.length < 5 && n < 10; n++) {
      var d = plus(day, n);
      if (weekend(d)) continue;
      var sent = log.filter(function (l) { return l.did === 'done' && l.day === d; })[0];
      if (sent) {
        var was = data.items.filter(function (i) { return i.id === sent.id; })[0];
        out.push({ day: d, kind: 'done', text: was ? was.text.split('\n')[0] : sent.id }); continue;
      }
      var planned = data.ahead.filter(function (a) { return a.day === d; });
      if (planned.length) { planned.forEach(function (a) { out.push({ day: d, kind: a.kind, text: a.text }); }); continue; }
      var x = pick(data, sim, d);
      if (!x) continue;
      out.push({ day: d, kind: 'pick', text: x.text.split('\n')[0], item: x });
      sim.push({ id: x.id, slug: x.slug, path: x.path, topic: x.topic, day: d, did: 'done' });
    }
    return out;
  }
  if (typeof module !== 'undefined') { module.exports = { pick: pick, week: week, weekend: weekend }; return; }

  var box = document.getElementById('plan'), data = JSON.parse(document.getElementById('plan-data').textContent);
  var log = [], extra = false, opened = '';
  var today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Sofia', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  function el(tag, text, cls) { var e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
  function button(text, cls, act) { var b = el('button', text, cls); b.type = 'button'; b.addEventListener('click', function () { act(b); }); return b; }
  function dayName(d) { return new Date(d + 'T12:00Z').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' }); }

  function send(did, x, day) {
    var f = new URLSearchParams({ mark: did });
    if (day) f.append('day', day);
    if (x) ['id', 'slug', 'path', 'topic'].forEach(function (k) { f.append(k, x[k]); });
    return fetch('?', { method: 'POST', body: f, credentials: 'same-origin' }).then(read);
  }
  function read(r) {
    if (!r.ok) throw new Error(r.status);
    return r.json().then(function (own) { log = data.seed.concat(own); draw(own.length); });
  }
  function failed() { box.prepend(el('p', 'That was not saved. Reload the page and try again.')); }

  // One post: its pictures, caption and buttons. later is the day it is scheduled for, if not today.
  function post(x, later) {
    var row = el('div', '', 'pp'), pics = el('div', '', 'pp-i'), side = el('div', '', 'pp-t');
    x.images.forEach(function (s) {
      var a = el('a'), i = el('img');
      a.href = data.src[s] + '&d=1'; a.download = s + '.png'; i.loading = 'lazy'; i.src = data.src[s]; i.alt = 'Picture to post'; i.width = i.height = 420;
      a.append(i); pics.append(a);
    });
    side.append(el('p', x.images.length > 1 ? 'Tap each picture to download it, and post them together in this order.' : 'Tap the picture to download it.'));
    var t = el('textarea'); t.readOnly = true; t.rows = 11; t.value = x.text; t.setAttribute('aria-label', 'Caption'); side.append(t);
    side.append(button('Copy the caption', '', function (b) {
      navigator.clipboard.writeText(x.text).then(function () { b.textContent = 'Copied'; }, function () { t.select(); });
    }));
    side.append(button(later ? 'I scheduled it' : 'I posted it', 'go', function () { extra = false; opened = ''; send('done', x, later).catch(failed); }));
    side.append(button('Show me another', '', function () { opened = later || ''; send('skip', x).catch(failed); }));
    row.append(pics, side);
    return row;
  }

  function draw(own) {
    box.textContent = '';
    var posted = log.some(function (l) { return l.did === 'done' && l.day === today; });
    var x = pick(data, log, today), rest = posted || weekend(today);
    box.append(el('h2', posted ? 'Today\u2019s post is done' : rest ? 'No post needed at the weekend' : 'Post this today, around 6 PM'));
    if (rest && !extra) {
      if (x) box.append(button('Show me one more anyway', '', function () { extra = true; draw(own); }));
    } else if (x) box.append(el('p', x.why), post(x));
    else box.append(el('p', 'Nothing left to suggest today.'));
    if (own) box.append(button('Undo my last click', '', function () { send('undo').catch(failed); }));
    // Today's pick counts as posted when looking ahead.
    var sim = !rest && x ? log.concat([{ id: x.id, slug: x.slug, path: x.path, topic: x.topic, day: today, did: 'done' }]) : log;
    var list = el('ol');
    week(data, sim, today).forEach(function (w) {
      var li = el('li'), line = el('span', { done: 'Scheduled: ', figure: 'New figures due: ', article: 'New article: ', pick: '' }[w.kind] + w.text);
      if (w.kind === 'pick') {
        var d = el('details'), s = el('summary');
        s.append(el('b', dayName(w.day)), line); d.append(s, el('p', w.item.why), post(w.item, w.day)); d.open = opened === w.day; li.append(d);
      } else {
        li.append(el('b', dayName(w.day)), line);
        if (w.kind !== 'done') li.append(el('p', 'The picture will be here once this is out, so do this one on the day.'));
      }
      list.append(li);
    });
    box.append(el('h2', 'Next five weekdays'), el('p', 'Tap a day to get its picture and caption, and schedule it for 6 PM. Days you have not scheduled change by themselves when new figures or articles come out.'), list);
  }
  fetch('?state=1', { credentials: 'same-origin' }).then(read).catch(function () { box.textContent = 'The plan could not load. Reload the page.'; });
})();
