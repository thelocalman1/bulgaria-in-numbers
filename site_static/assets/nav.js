// Topic menus in the header. A click (or tap, or Enter) opens a menu; a click elsewhere or
// Escape closes it. On desktop the CSS also opens a menu on hover. The menu holding the
// current page is marked so the reader can see where they are.
(function () {
  var menus = [].slice.call(document.querySelectorAll('.site-head .menu'));
  var here = location.pathname;
  function close(except) {
    menus.forEach(function (m) {
      if (m !== except) m.querySelector('.menu-btn').setAttribute('aria-expanded', 'false');
    });
  }
  menus.forEach(function (m) {
    var btn = m.querySelector('.menu-btn');
    if ((m.getAttribute('data-paths') || '').split(' ').indexOf(here) >= 0) m.classList.add('current');
    [].forEach.call(m.querySelectorAll('a'), function (a) {
      if (a.getAttribute('data-path') === here) a.setAttribute('aria-current', 'page');
    });
    btn.addEventListener('click', function (ev) {
      ev.stopPropagation();
      var open = btn.getAttribute('aria-expanded') === 'true';
      close(m);
      btn.setAttribute('aria-expanded', open ? 'false' : 'true');
    });
  });
  [].forEach.call(document.querySelectorAll('.site-head .nav-link'), function (a) {
    a.getAttribute('data-prefix').split(' ').forEach(function (pre) {
      if (here.indexOf(pre) === 0) {
        a.classList.add('current');
        if (here === pre) a.setAttribute('aria-current', 'page');
      }
    });
  });
  document.addEventListener('click', function (ev) {
    if (!ev.target.closest || !ev.target.closest('.site-head .menu')) close(null);
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') {
      var openBtn = document.querySelector('.site-head .menu-btn[aria-expanded="true"]');
      close(null);
      if (openBtn) openBtn.focus();
    }
  });
})();
