// Interactive tooltips for the inline SVG charts (built by scripts/chart.py).
// - Mouse: hover anywhere over the plot to see the nearest month and its values.
// - Touch: tap a point, or slide a finger sideways along the chart. Vertical swipes still
//   scroll the page. Tap outside the chart to close the tooltip.
// - Keyboard: Tab to a chart, then Left/Right (Home/End) to step through the points, Esc to close.
// Without JavaScript each point keeps a <title>, and the table on the page has every value.
// Also wires the "Copy code" buttons of the embed boxes.
(function () {
  var NS = "http://www.w3.org/2000/svg";

  function setup(wrap) {
    var tip = wrap.querySelector(".tip");
    if (!tip) return;
    var current = null; // the svg showing a tooltip right now

    wrap.querySelectorAll("svg.chart").forEach(function (svg) {
      var cross = svg.querySelector(".crosshair");
      var names = { bg: "Bulgaria", ea: "Euro area" };
      try { if (svg.dataset.names) names = JSON.parse(svg.dataset.names); } catch (e) {}
      var keys = Object.keys(names);
      // Charts marked data-raw carry ready-formatted values (for example euros).
      var raw = svg.hasAttribute("data-raw");
      var hits = Array.prototype.slice.call(svg.querySelectorAll(".hit"));
      if (!hits.length) return;
      hits.forEach(function (r) {
        var t = r.querySelector("title");
        if (t) r.removeChild(t); // our tooltip replaces the browser's
      });
      var xs = hits.map(function (r) { return parseFloat(r.getAttribute("data-x")); });

      // One dot per series that follows the active point.
      var dots = {};
      keys.slice().reverse().forEach(function (k) {
        var c = document.createElementNS(NS, "circle");
        c.setAttribute("class", "focus s-" + k);
        c.setAttribute("r", "5");
        c.style.display = "none";
        svg.appendChild(c);
        dots[k] = c;
      });

      svg.setAttribute("tabindex", "0");
      var index = -1;

      function text(r) {
        var lines = ["<strong>" + r.getAttribute("data-label") + "</strong>"];
        keys.forEach(function (k) {
          var v = r.getAttribute("data-" + k);
          if (!v) return;
          var shown = raw ? v : v.replace("*", "") + "%" + (v.indexOf("*") > -1 ? " (flash)" : "");
          lines.push('<span class="tip-row"><i class="key s-' + k + '"></i>' + names[k] + ": " + shown + "</span>");
        });
        return lines.join("<br>");
      }

      function show(i) {
        if (i < 0 || i >= hits.length) return;
        if (current && current !== svg) current.dispatchEvent(new Event("bin-hide"));
        current = svg;
        index = i;
        var r = hits[i], x = xs[i];
        cross.setAttribute("x1", x); cross.setAttribute("x2", x);
        keys.forEach(function (k) {
          var y = r.getAttribute("data-y-" + k);
          if (y === null) { dots[k].style.display = "none"; return; }
          dots[k].setAttribute("cx", x); dots[k].setAttribute("cy", y);
          dots[k].style.display = "";
        });
        tip.innerHTML = text(r);
        tip.hidden = false;
        wrap.classList.add("active");
        // Place the tooltip beside the point, flipping to the left near the right edge.
        var m = svg.getScreenCTM(), box = wrap.getBoundingClientRect();
        if (!m) return;
        var pt = svg.createSVGPoint(); pt.x = x; pt.y = 0;
        var px = pt.matrixTransform(m).x - box.left;
        var w = tip.offsetWidth, left = px + 14;
        if (left + w > wrap.clientWidth) left = px - 14 - w;
        tip.style.left = Math.max(0, left) + "px";
      }

      function hide() {
        index = -1;
        tip.hidden = true;
        wrap.classList.remove("active");
        keys.forEach(function (k) { dots[k].style.display = "none"; });
        if (current === svg) current = null;
      }
      svg.addEventListener("bin-hide", hide);

      function nearest(clientX) {
        var m = svg.getScreenCTM();
        if (!m) return -1;
        var pt = svg.createSVGPoint(); pt.x = clientX; pt.y = 0;
        var x = pt.matrixTransform(m.inverse()).x, best = 0;
        for (var i = 1; i < xs.length; i++) if (Math.abs(xs[i] - x) < Math.abs(xs[best] - x)) best = i;
        return best;
      }

      svg.addEventListener("pointermove", function (e) { show(nearest(e.clientX)); });
      svg.addEventListener("pointerdown", function (e) { show(nearest(e.clientX)); });
      svg.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") hide(); });
      svg.addEventListener("focus", function () { show(index > -1 ? index : hits.length - 1); });
      svg.addEventListener("blur", hide);
      svg.addEventListener("keydown", function (e) {
        var i = index > -1 ? index : hits.length - 1;
        if (e.key === "ArrowLeft") i = Math.max(0, i - 1);
        else if (e.key === "ArrowRight") i = Math.min(hits.length - 1, i + 1);
        else if (e.key === "Home") i = 0;
        else if (e.key === "End") i = hits.length - 1;
        else if (e.key === "Escape") { hide(); return; }
        else return;
        e.preventDefault();
        show(i);
      });
    });

    // A tap anywhere outside the chart closes its tooltip (touch has no "leave").
    document.addEventListener("pointerdown", function (e) {
      if (current && !wrap.contains(e.target)) current.dispatchEvent(new Event("bin-hide"));
    });
  }

  var n = 0;
  document.querySelectorAll(".chart-wrap").forEach(function (wrap) {
    var tip = wrap.querySelector(".tip");
    if (tip && !tip.id) tip.id = "chart-tip-" + (++n);
    setup(wrap);
  });

  // Embed boxes: show the copy button only when the clipboard can be used.
  document.querySelectorAll(".embed-box").forEach(function (box) {
    var area = box.querySelector("textarea"), btn = box.querySelector(".copy");
    if (!area || !btn) return;
    area.addEventListener("focus", function () { area.select(); });
    if (!navigator.clipboard) return;
    btn.hidden = false;
    btn.addEventListener("click", function () {
      navigator.clipboard.writeText(area.value).then(function () {
        btn.textContent = "Copied";
        setTimeout(function () { btn.textContent = "Copy code"; }, 2000);
      }, function () { area.select(); });
    });
  });
  // Share: on phones the phone's own share menu (with the chart image when allowed), elsewhere
  // the box with X, Facebook and Copy link. Nothing is loaded from X or Facebook until a link is clicked.
  var phone = window.matchMedia && matchMedia("(pointer: coarse)").matches && !!navigator.share;
  document.querySelectorAll(".share-box").forEach(function (box) {
    var url = box.getAttribute("data-url"), title = box.getAttribute("data-title"),
        png = box.getAttribute("data-png"), copy = box.querySelector(".copy-link"), file = null;
    if (copy && navigator.clipboard) {
      copy.hidden = false;
      copy.addEventListener("click", function () {
        navigator.clipboard.writeText(url).then(function () {
          copy.textContent = "Link copied";
          setTimeout(function () { copy.textContent = "Copy link"; }, 2000);
        });
      });
    }
    if (!phone) return;
    // The image is fetched before the tap, because phones allow the share menu only right
    // after a tap and a download in between can use that up.
    function load() {
      if (!png || file || !window.File || !navigator.canShare) return;
      fetch(png).then(function (r) { return r.ok ? r.blob() : null; }).then(function (b) {
        if (!b) return;
        var f = new File([b], "bulgaria-in-numbers-" + png.split("/").pop(), { type: "image/png" });
        if (navigator.canShare({ files: [f] })) file = f;
      }).catch(function () {});
    }
    if (window.IntersectionObserver) {
      var io = new IntersectionObserver(function (es) {
        if (es[0].isIntersecting) { load(); io.disconnect(); }
      }, { rootMargin: "400px" });
      io.observe(box);
    } else load();
    box.querySelector("summary").addEventListener("click", function (e) {
      e.preventDefault();
      var data = file ? { files: [file], title: title, text: title + " " + url }
                      : { title: title, text: title, url: url };
      navigator.share(data).catch(function (err) {
        // A refused image share (not the reader closing the menu) falls back to the link.
        if (file && err && err.name !== "AbortError") navigator.share({ title: title, text: title, url: url }).catch(function () {});
      });
    });
  });
})();
