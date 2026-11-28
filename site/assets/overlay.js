// The intro over MAYANK on a first visit, and the two panels behind the small controls: the sandbox
// and "what's real". Native modal dialogs: focus stays inside, Esc closes, and focus returns to the
// control that opened them. Keys typed in a panel never reach MAYANK's own shortcuts.
(function () {
  "use strict";
  const KEY = "mayank-site.intro.v1";
  const $ = id => document.getElementById(id);
  const intro = $("ms-intro");
  const dialogs = [...document.querySelectorAll("dialog.ms")];
  const remembered = () => { try { return localStorage.getItem(KEY) === "dismissed"; } catch (_) { return false; } };
  const remember = () => { try { localStorage.setItem(KEY, "dismissed"); } catch (_) { /* shown again next visit */ } };
  const returnTo = new Map();

  function open(id, from, target) {
    const d = $(id);
    if (!d || typeof d.showModal !== "function") return;
    for (const o of dialogs) if (o.open) o.close();
    returnTo.set(d, from);
    d.showModal();
    const t = target && $(target);
    if (t) t.scrollIntoView({ block: "start" });
  }

  for (const d of dialogs) {
    d.addEventListener("keydown", e => e.stopPropagation());   // MAYANK's shortcuts listen on the document
    d.addEventListener("click", e => { if (e.target === d && d !== intro) d.close(); });   // the backdrop
    if (d === intro) d.addEventListener("cancel", remember);                                 // Esc
    d.addEventListener("close", () => {
      if (d === intro) remember();
      const back = returnTo.get(d);
      returnTo.delete(d);
      if (back && back.isConnected && !dialogs.some(o => o.open)) back.focus();
    });
    for (const b of d.querySelectorAll("[data-close]")) b.addEventListener("click", () => d.close());
  }

  const barButton = id => document.querySelector(`#ms-bar [data-open="${id}"]`);
  for (const b of document.querySelectorAll("[data-dismiss], [data-open]")) {
    b.addEventListener("click", () => {
      const inIntro = intro && intro.contains(b);
      if (b.hasAttribute("data-dismiss")) { remember(); if (intro && intro.open) intro.close(); }
      if (b.dataset.open) open(b.dataset.open, inIntro ? barButton(b.dataset.open) : b, b.dataset.target);
    });
  }

  if (intro && typeof intro.showModal === "function" && !remembered()) intro.showModal();
})();
