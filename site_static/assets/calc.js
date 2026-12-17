// "What 100 euros from an earlier month costs now" on the inflation page. The build writes
// the official index (Eurostat HICP, 2025=100) into data-index and the default answer into
// the page, so without JavaScript the page still shows a correct figure. The slider picks
// the month; this only redoes the same sum, 100 x index(now) / index(month).
(function () {
  var box = document.querySelector(".calc[data-index]");
  if (!box) return;
  var idx = JSON.parse(box.getAttribute("data-index"));
  var now = box.getAttribute("data-now"), nowLabel = box.getAttribute("data-now-label");
  var slider = document.getElementById("calc-month"), when = document.getElementById("calc-when"),
      out = document.getElementById("calc-out"), txt = document.getElementById("calc-text");
  var periods = JSON.parse(slider.getAttribute("data-periods"));
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
                "September", "October", "November", "December"];
  function name(p) { return MONTHS[+p.slice(5) - 1] + " " + p.slice(0, 4); }
  function update() {
    var p = periods[+slider.value];
    if (!p || !idx[p] || !idx[now]) return;
    when.textContent = name(p);
    slider.setAttribute("aria-valuetext", name(p));
    out.textContent = "\u20AC" + (100 * idx[now] / idx[p]).toFixed(2);
    txt.textContent = "is what the same mix of goods and services costs in " + nowLabel +
      ", if its price moved with all consumer prices in Bulgaria since " + name(p) + ".";
  }
  slider.addEventListener("input", update);
})();
