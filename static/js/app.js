// SmartLib front-end helpers (no libraries needed).
(function () {
  "use strict";

  // Mobile sidebar
  document.querySelectorAll("[data-toggle-nav]").forEach(function (btn) {
    btn.addEventListener("click", function () { document.body.classList.toggle("nav-open"); });
  });

  // Close toasts, and hide success ones after a few seconds
  document.querySelectorAll(".toast").forEach(function (t) {
    var close = t.querySelector("button");
    if (close) close.addEventListener("click", function () { t.remove(); });
    if (t.classList.contains("success") || t.classList.contains("info")) {
      setTimeout(function () { t.style.transition = "opacity .4s"; t.style.opacity = "0"; setTimeout(function () { t.remove(); }, 400); }, 6000);
    }
  });

  // Confirm dangerous buttons
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("click", function (e) { if (!window.confirm(el.getAttribute("data-confirm"))) e.preventDefault(); });
  });

  // Live "price in Rupees" preview on book and purchase forms
  var ratesEl = document.getElementById("rates-data");
  if (ratesEl) {
    var rates = JSON.parse(ratesEl.textContent);
    var cur = document.querySelector("select[name=currency]");
    var price = document.querySelector("input[name=price_original], input[name=unit_price]");
    var qty = document.querySelector("input[name=quantity]");
    var box = document.getElementById("convert");
    var fmt = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
    var update = function () {
      var rate = parseFloat(rates[cur.value] || "0");
      var p = parseFloat(price.value || "0");
      var q = qty ? parseInt(qty.value || "1", 10) : 1;
      if (!rate || !p) { box.classList.remove("show"); return; }
      var opt = cur.options[cur.selectedIndex].text;
      box.innerHTML = (qty ? "Total: " : "In Rupees: ") + "<span>" + fmt.format(p * rate * q) + "</span>" +
        (rate !== 1 ? "<small style='font-weight:500;opacity:.8'>&nbsp;(1 " + opt.split(" ")[0] + " = ₹" + rate + ")</small>" : "");
      box.classList.add("show");
    };
    [cur, price, qty].forEach(function (el) { if (el) { el.addEventListener("input", update); el.addEventListener("change", update); } });
    update();
  }

  // Login role tabs
  var tabs = document.querySelectorAll(".role-tabs button");
  if (tabs.length) {
    var roleInput = document.querySelector("input[name=role]");
    var idLabel = document.getElementById("id-label");
    var idInput = document.querySelector("input[name=member_id]");
    var labels = { LIBRARIAN: ["Employee ID", "e.g. LIB001"], STAFF: ["Staff ID", "e.g. STF001"], STUDENT: ["USN", "e.g. 1KS23IS001"] };
    var pick = function (role) {
      tabs.forEach(function (b) { b.classList.toggle("on", b.dataset.role === role); b.setAttribute("aria-selected", b.dataset.role === role); });
      roleInput.value = role;
      idLabel.textContent = labels[role][0];
      idInput.placeholder = labels[role][1];
    };
    tabs.forEach(function (b) { b.addEventListener("click", function () { pick(b.dataset.role); idInput.focus(); }); });
    pick(roleInput.value || "STUDENT");
    document.querySelectorAll("[data-demo]").forEach(function (b) {
      b.addEventListener("click", function () {
        var d = b.dataset.demo.split("|");
        pick(d[0]); idInput.value = d[1]; document.querySelector("input[name=password]").value = d[2];
      });
    });
  }

  // Kiosk: keep the scanner field focused and reset after inactivity
  var kioskInput = document.querySelector(".scan-zone input:not([type=hidden])");
  if (kioskInput) {
    kioskInput.focus();
    document.addEventListener("click", function (e) { if (!e.target.closest("button, a")) kioskInput.focus(); });
    var timeout = parseInt(document.body.dataset.timeout || "0", 10);
    if (timeout && document.body.dataset.member === "1") {
      var timer; var reset = function () { clearTimeout(timer); timer = setTimeout(function () { document.getElementById("done-form").submit(); }, timeout * 1000); };
      ["keydown", "click"].forEach(function (ev) { document.addEventListener(ev, reset); });
      reset();
    }
  }
  var clock = document.getElementById("clock");
  if (clock) {
    var tick = function () { clock.textContent = new Date().toLocaleString("en-IN", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); };
    tick(); setInterval(tick, 15000);
  }
})();

// Press "/" to jump to search
document.addEventListener("keydown", function (e) {
  var box = document.querySelector(".search input");
  if (e.key === "/" && box && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); box.focus(); }
});
