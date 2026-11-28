// Small helpers shared by the quiz and the belief sandbox: building DOM without innerHTML (so text a
// visitor types is never parsed as markup), number formatting, and localStorage that fails quietly.
(function (root) {
  "use strict";
  const SVG = "http://www.w3.org/2000/svg";

  function build(el, attrs, kids) {
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === false || v === null || v === undefined) continue;
      if (k === "class") el.setAttribute("class", v);
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.append(kid instanceof Node ? kid : String(kid));
    }
    return el;
  }
  const h = (tag, attrs, ...kids) => build(document.createElement(tag), attrs, kids);
  const s = (tag, attrs, ...kids) => build(document.createElementNS(SVG, tag), attrs, kids);

  const MINUS = "−";
  // A number with a fixed number of decimals, written with a real minus sign.
  const fixed = (x, d) => (x < 0 ? MINUS : "") + Math.abs(x).toFixed(d);
  // The same, always signed: +2.302585 or −1.098612.
  const signed = (x, d) => (x < 0 ? MINUS : "+") + Math.abs(x).toFixed(d);
  // A probability as a percentage: 0.958904 -> "95.89%" (d decimals), trailing ".0" kept off when d is 1.
  const pct = (p, d = 2) => {
    const t = (p * 100).toFixed(d);
    return (d === 1 && t.endsWith(".0") ? t.slice(0, -2) : t) + "%";
  };

  // localStorage, if this browser allows it. A private window or blocked storage just means nothing is kept.
  function store(key) {
    return {
      load() { try { return JSON.parse(root.localStorage.getItem(key) || "null"); } catch (_) { return null; } },
      save(value) { try { root.localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* not kept */ } },
      clear() { try { root.localStorage.removeItem(key); } catch (_) { /* nothing kept */ } },
    };
  }

  const reducedMotion = () => {
    try { return root.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (_) { return false; }
  };

  root.AlterUI = Object.freeze({ h, s, fixed, signed, pct, store, reducedMotion, MINUS });
})(self);
