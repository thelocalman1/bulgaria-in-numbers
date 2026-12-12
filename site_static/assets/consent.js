// Cookie consent for Google Analytics. Included only when build_site.GA_MEASUREMENT_ID is set.
// Nothing from Google loads until the reader presses "Accept". The choice is kept in this
// browser (localStorage "analytics-consent") and can be changed from the footer link
// "Cookie settings". Declining after accepting deletes the Analytics cookies.
(function () {
  var me = document.currentScript;
  var id = me && me.getAttribute("data-ga");
  if (!id) return;
  var KEY = "analytics-consent";
  var loaded = false;

  function saved() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function save(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }

  function load() {
    if (loaded) return;
    loaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    // Consent Mode v2: analytics only. Advertising storage and ad personalization stay off.
    gtag("consent", "default", {
      analytics_storage: "granted", ad_storage: "denied",
      ad_user_data: "denied", ad_personalization: "denied"
    });
    gtag("js", new Date());
    gtag("config", id, { allow_google_signals: false, allow_ad_personalization_signals: false });
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(id);
    document.head.appendChild(s);
  }

  function clearCookies() {
    var host = location.hostname, parts = host.split(".");
    var domains = ["", host, "." + host];
    if (parts.length > 2) domains.push("." + parts.slice(-2).join("."));
    document.cookie.split(";").forEach(function (c) {
      var name = c.split("=")[0].trim();
      if (name !== "_ga" && name.indexOf("_ga_") !== 0 && name !== "_gid") return;
      domains.forEach(function (d) {
        document.cookie = name + "=; Max-Age=0; path=/" + (d ? "; domain=" + d : "");
      });
    });
  }

  var box;
  function close() { if (box) { box.remove(); box = null; } }
  function decide(v) {
    var was = saved();
    save(v);
    close();
    if (v === "granted") load();
    else if (was === "granted") {
      if (window.gtag) gtag("consent", "update", { analytics_storage: "denied" });
      clearCookies();
      // Reload so the Analytics script already on the page stops running.
      if (loaded) location.reload();
    }
  }

  function show() {
    if (box) return;
    box = document.createElement("div");
    box.className = "cookie-box";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Cookie choice");
    box.innerHTML =
      '<p>May we count your visit with Google Analytics? It sets cookies and tells us which ' +
      'pages people read, so we know what to improve. Nothing is loaded unless you agree. ' +
      '<a href="/privacy/#analytics">Details</a></p>' +
      '<div class="cookie-buttons">' +
      '<button type="button" data-v="granted">Accept</button>' +
      '<button type="button" data-v="denied">Decline</button></div>';
    box.addEventListener("click", function (ev) {
      var v = ev.target.getAttribute && ev.target.getAttribute("data-v");
      if (v) decide(v);
    });
    document.body.appendChild(box);
  }

  document.querySelectorAll(".cookie-settings").forEach(function (b) {
    b.hidden = false;
    b.addEventListener("click", function (ev) { ev.preventDefault(); show(); });
  });

  var choice = saved();
  if (choice === "granted") load();
  else if (choice !== "denied") show();
})();
