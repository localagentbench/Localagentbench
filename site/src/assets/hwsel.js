/* Fase 1.2: selector de hardware con URL compartible (?view=...). Portada / y /es/, resultados /results/ y /es/resultados/. */
(function () {
  "use strict";
  var PARAM = "view";
  var HOME_IDS = ["8gb", "16gb", "24gb", "mac-m2", "a100-80gb", "rtx3070-8gb"];
  var FITS = ["fits-8gb", "fits-16gb", "fits-24gb"];
  var TIER_IDS = HOME_IDS.concat(["own-sampling-20261214", "colibri-20261217"]);

  function getParam() {
    try { return new URLSearchParams(location.search).get(PARAM); } catch (e) { return null; }
  }
  // Escribe (o borra, si value es null) ?view= conservando el resto de la query y el #hash. Sin recargar.
  function setParam(value) {
    try {
      var u = new URL(location.href);
      if (value === null) u.searchParams.delete(PARAM); else u.searchParams.set(PARAM, value);
      var next = u.pathname + u.search + u.hash;
      if (next !== location.pathname + location.search + location.hash) history.replaceState(history.state, "", next);
    } catch (e) {}
  }
  function shareUrl() {
    try { return new URL(location.href).href; } catch (e) { return location.href; }
  }
  function fallbackCopy(text) {
    var ta = null, ok = false;
    try {
      ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", "");
      ta.style.position = "fixed"; ta.style.top = "0"; ta.style.left = "0"; ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus(); ta.select();
      try { ta.setSelectionRange(0, text.length); } catch (e) {}
      ok = !!(document.execCommand && document.execCommand("copy"));
    } catch (e) { ok = false; }
    try { if (ta && ta.parentNode) ta.parentNode.removeChild(ta); } catch (e) {}
    return ok;
  }
  function wireCopy(btn, status, manual) {
    if (!btn) return;
    var timer = null;
    function show(copied) {
      try {
        if (timer) { clearTimeout(timer); timer = null; }
        if (copied) {
          if (manual) manual.hidden = true;
          if (status) status.textContent = status.getAttribute("data-done") || "";
          timer = setTimeout(function () { if (status) status.textContent = ""; }, 2500);
        } else if (manual) {
          manual.value = shareUrl(); manual.hidden = false;
          try { manual.focus(); manual.select(); } catch (e) {}
          if (status) status.textContent = status.getAttribute("data-manual") || "";
        }
      } catch (e) {}
    }
    btn.addEventListener("click", function () {
      var text = shareUrl();
      try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function" && window.isSecureContext !== false) {
          navigator.clipboard.writeText(text).then(function () { show(true); }, function () { show(fallbackCopy(text)); });
          return;
        }
      } catch (e) {}
      show(fallbackCopy(text));
    });
  }

  // ---------------- Portada ----------------
  function initHome() {
    var box = document.getElementById("hw-selector");
    if (!box) return;
    var inputs = Array.prototype.slice.call(box.querySelectorAll('input[name="hwsel"]'));
    var valid = inputs.map(function (i) { return i.value; });
    var link = document.getElementById("hwsel-results");
    var results = box.getAttribute("data-results") || "/results/";
    var cards = Array.prototype.slice.call(document.querySelectorAll(".pick .tiercard"));
    function cardId(card) {
      var a = card.querySelector("a.tiercard-meta");
      var h = a ? (a.getAttribute("href") || "") : "";
      var i = h.indexOf("#");
      return i >= 0 ? h.slice(i + 1) : "";
    }
    function fitsCards(v) {
      var n = parseInt(v.slice(5), 10);
      return cards.filter(function (c) { var id = cardId(c); var g = /^(\d+)gb$/.exec(id); return g && parseInt(g[1], 10) <= n; })
        .map(cardId);
    }
    function current() {
      for (var i = 0; i < inputs.length; i++) if (inputs[i].checked) return inputs[i].value;
      return "all";
    }
    function apply(v) {
      var shown = null;
      if (v !== "all") shown = FITS.indexOf(v) >= 0 ? fitsCards(v) : [v];
      cards.forEach(function (c) {
        var on = !shown || shown.indexOf(cardId(c)) >= 0;
        c.hidden = !on;
        c.classList.toggle("hwsel-match", !!shown && on);
      });
      if (link) link.setAttribute("href", v === "all" ? results : results + "?" + PARAM + "=" + encodeURIComponent(v));
    }
    function select(v, write) {
      var ok = valid.indexOf(v) >= 0;
      var val = ok ? v : "all";
      inputs.forEach(function (i) { i.checked = i.value === val; });
      apply(val);
      if (write || !ok) setParam(val === "all" ? null : val);
    }
    inputs.forEach(function (i) {
      i.addEventListener("change", function () { if (i.checked) { apply(i.value); setParam(i.value === "all" ? null : i.value); } });
    });
    var p = getParam();
    if (p !== null) select(p, false); else apply(current());
    window.addEventListener("popstate", function () { var q = getParam(); select(q === null ? "all" : q, false); });
    wireCopy(document.getElementById("hwsel-copy"), document.getElementById("hwsel-status"), document.getElementById("hwsel-manual"));
    box.hidden = false;
  }

  // ---------------- Resultados ----------------
  function initResults() {
    var f = document.getElementById("vramtoggle");
    if (!f) return;
    var cum = document.getElementById("view-cum"), tiers = document.getElementById("view-tiers");
    if (!cum || !tiers) return;
    var radios = Array.prototype.slice.call(f.querySelectorAll('input[name="vview"]'));
    var es = (document.documentElement.lang || "").toLowerCase().indexOf("es") === 0;
    // Control discreto «Copiar enlace» junto al selector «View».
    var wrap = document.createElement("span");
    wrap.className = "hwsel-results";
    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "hwsel-copy"; btn.id = "hwsel-copy";
    btn.textContent = es ? "Copiar enlace" : "Copy link";
    var st = document.createElement("span");
    st.className = "hwsel-status"; st.id = "hwsel-status"; st.setAttribute("role", "status"); st.setAttribute("aria-live", "polite");
    st.setAttribute("data-done", es ? "Enlace copiado" : "Link copied");
    st.setAttribute("data-manual", es ? "Copia este enlace:" : "Copy this link:");
    var manual = document.createElement("input");
    manual.type = "text"; manual.readOnly = true; manual.hidden = true; manual.className = "hwsel-manual"; manual.id = "hwsel-manual";
    manual.setAttribute("aria-label", es ? "Enlace para compartir" : "Link to share");
    wrap.appendChild(btn); wrap.appendChild(st);
    f.appendChild(wrap); f.appendChild(manual);
    wireCopy(btn, st, manual);

    function radioFor(v) { return v === "tiers" ? "tiers" : (FITS.indexOf(v) >= 0 ? v.slice(5) : null); }
    function showView(rv) {
      radios.forEach(function (r) { r.checked = r.value === rv; });
      tiers.hidden = rv !== "tiers";
      cum.hidden = rv === "tiers";
      Array.prototype.forEach.call(cum.querySelectorAll("section.cum"), function (s) { s.hidden = s.id !== "all-" + rv; });
    }
    function currentParam() {
      for (var i = 0; i < radios.length; i++) if (radios[i].checked) return radios[i].value === "tiers" ? null : "fits-" + radios[i].value;
      return null;
    }
    function isValid(v) { return v === "tiers" || FITS.indexOf(v) >= 0 || (TIER_IDS.indexOf(v) >= 0 && !!document.getElementById(v)); }
    function fromUrl(scroll) {
      var p = getParam();
      if (p === null) return;
      if (!isValid(p)) { showView("tiers"); setParam(null); return; }
      var rv = radioFor(p);
      if (rv !== null) { showView(rv); if (p === "tiers") setParam(null); return; }
      // Tier o serie individual: vista «un tier a la vez» y desplazamiento a su sección.
      showView("tiers");
      if (scroll && !location.hash) {
        var sec = document.getElementById(p);
        if (sec) setTimeout(function () { try { sec.scrollIntoView(); } catch (e) {} }, 0);
      }
    }
    f.addEventListener("change", function (e) {
      if (!e.target || e.target.name !== "vview") return;
      setParam(currentParam());
    });
    fromUrl(true);
    window.addEventListener("popstate", function () { if (getParam() === null) showView("tiers"); else fromUrl(false); });
  }

  function init() { try { initHome(); } catch (e) {} try { initResults(); } catch (e) {} }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
