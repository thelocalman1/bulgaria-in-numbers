// "Support us" card on long pages (indicator pages and articles). It slides in once the reader
// has scrolled past the middle of the page. Closing it hides it for 30 days, clicking through to
// Ko-fi hides it for 180 days. It never shows while the cookie banner is open, and only once per
// visit. Not modal: no focus trap, the page stays usable. Escape closes it.
(function () {
  var box = document.querySelector('.support-pop');
  if (!box) return;
  var KEY = 'support-pop-until', DAY = 864e5;
  function get(k, s) { try { return (s || localStorage).getItem(k); } catch (e) { return null; } }
  function set(k, v, s) { try { (s || localStorage).setItem(k, v); } catch (e) {} }
  if (Number(get(KEY) || 0) > Date.now() || get(KEY, sessionStorage)) return;
  var shown = false;
  function hide(days) {
    box.classList.remove('open');
    setTimeout(function () { box.hidden = true; }, 400);
    set(KEY, String(Date.now() + days * DAY));
    document.removeEventListener('keydown', onKey);
  }
  function onKey(e) { if (e.key === 'Escape') hide(30); }
  function check() {
    if (shown) return;
    var doc = document.documentElement;
    var long = doc.scrollHeight > window.innerHeight * 2;
    var past = (window.scrollY + window.innerHeight / 2) / doc.scrollHeight >= 0.5;
    if (!long || !past || document.querySelector('.cookie-box')) return;
    shown = true;
    set(KEY, '1', sessionStorage);
    window.removeEventListener('scroll', onScroll);
    box.hidden = false;
    requestAnimationFrame(function () { requestAnimationFrame(function () { box.classList.add('open'); }); });
    document.addEventListener('keydown', onKey);
  }
  var t;
  function onScroll() { if (!t) t = setTimeout(function () { t = null; check(); }, 150); }
  window.addEventListener('scroll', onScroll, { passive: true });
  box.querySelector('.support-pop-close').addEventListener('click', function () { hide(30); });
  box.querySelector('.support-pop-later').addEventListener('click', function () { hide(30); });
  box.querySelector('.support-pop-go').addEventListener('click', function () { hide(180); });
})();
