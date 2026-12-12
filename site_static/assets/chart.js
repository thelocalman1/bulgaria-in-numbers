// Hover tooltip and crosshair for the inline SVG charts.
document.querySelectorAll(".chart-wrap").forEach(function (wrap) {
  var tip = wrap.querySelector(".tip");
  wrap.querySelectorAll("svg").forEach(function (svg) {
  var cross = svg.querySelector(".crosshair");
  var names = { bg: "Bulgaria", ea: "Euro area" };
  // A chart can rename its series, e.g. data-names='{"bg":"Basket"}'.
  if (svg.hasAttribute("data-names")) {
    try { names = JSON.parse(svg.getAttribute("data-names")); } catch (e) {}
  }
  // Charts marked data-raw carry ready-formatted values (for example euros).
  var raw = svg.hasAttribute("data-raw");
  function show(rect) {
    var x = rect.getAttribute("data-x");
    cross.setAttribute("x1", x); cross.setAttribute("x2", x);
    var lines = ["<strong>" + rect.getAttribute("data-label") + "</strong>"];
    Object.keys(names).forEach(function (k) {
      var v = rect.getAttribute("data-" + k);
      if (v && raw) lines.push(names[k] + ": " + v);
      else if (v) lines.push(names[k] + ": " + v.replace("*", "") + "%" + (v.indexOf("*") > -1 ? " (flash)" : ""));
    });
    tip.innerHTML = lines.join("<br>");
    tip.hidden = false; wrap.classList.add("active");
    var scale = svg.getBoundingClientRect().width / svg.viewBox.baseVal.width;
    var px = x * scale, w = tip.offsetWidth;
    tip.style.left = Math.max(0, Math.min(px + 12, wrap.clientWidth - w)) + "px";
  }
  function hide() { tip.hidden = true; wrap.classList.remove("active"); }
  svg.querySelectorAll(".hit").forEach(function (r) {
    r.addEventListener("mouseenter", function () { show(r); });
    r.addEventListener("touchstart", function () { show(r); }, { passive: true });
  });
  svg.addEventListener("mouseleave", hide);
  });
});
