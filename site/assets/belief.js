// "Watch a belief update": a belief and a confidence, the assumptions it rests on, and evidence for
// or against either, with every step of the arithmetic in beliefs.js printed as it happens.
// The questions it asks are fixed templates picked by simple rules; no model is involved.
// Everything runs in this page. The belief is kept only in this browser's localStorage, if allowed.
(function () {
  "use strict";
  const form = document.getElementById("b-form");
  if (!form) return;
  const M = window.AlterMath, U = window.AlterUI;
  const { h, pct, fixed, signed, MINUS } = U;
  const saved = U.store("mayank-site.belief.v1");
  const MAX_ASSUMPTIONS = 3, MAX_EVIDENCE = 12;
  const DIRECTIONS = ["supports", "contradicts"], STRENGTHS = Object.keys(M.BF);
  const $ = id => document.getElementById(id);
  const el = {
    text: $("b-text"), p: $("b-p"), range: $("b-p-range"), pLabel: $("b-p-label"), assumptions: $("b-assumptions"),
    addAssumption: $("b-add-assumption"), about: $("b-about"), note: $("b-note"), error: $("b-error"),
    evidence: $("b-evidence"), evidenceEmpty: $("b-evidence-empty"), readout: $("b-readout"),
    example: $("b-example"), reset: $("b-reset"), clearAll: $("clear-all"),
  };

  const blank = () => ({ text: "", p: 70, assumptions: [], evidence: [], outcome: null, next: 1 });
  const EXAMPLE = () => ({
    text: "The team ships the release by Friday.", p: 70, outcome: null, next: 4,
    assumptions: [{ id: "a1", text: "The test suite passes on the release branch.", p: 90 }],
    evidence: [
      { id: "e2", about: "belief", direction: "supports", strength: "moderate", note: "Every planned change is merged." },
      { id: "e3", about: "a1", direction: "contradicts", strength: "strong", note: "Two tests failed in last night's run." },
    ],
  });

  const pctOK = v => Number.isInteger(v) && v >= 0 && v <= 100;
  function valid(v) {
    if (!v || typeof v.text !== "string" || !pctOK(v.p) || !Array.isArray(v.assumptions) || !Array.isArray(v.evidence)
        || !Number.isInteger(v.next) || !(v.outcome === null || v.outcome === 0 || v.outcome === 1)) return false;
    if (v.assumptions.some(a => !a) || v.evidence.some(e => !e)) return false;
    const ids = new Set(v.assumptions.map(a => a.id));
    return v.assumptions.length <= MAX_ASSUMPTIONS && v.evidence.length <= MAX_EVIDENCE
      && v.assumptions.every(a => typeof a.id === "string" && typeof a.text === "string" && pctOK(a.p))
      && v.evidence.every(e => typeof e.id === "string" && (e.about === "belief" || ids.has(e.about))
        && DIRECTIONS.includes(e.direction) && STRENGTHS.includes(e.strength) && typeof e.note === "string");
  }
  let state = saved.load();
  if (!valid(state)) state = blank();
  const commit = () => saved.save(state);

  // ---------------------------------------------------------------- the numbers
  const pairs = about => state.evidence.filter(e => e.about === about).map(e => [e.direction, e.strength]);
  function compute() {
    const belief = M.trace(state.p / 100, pairs("belief"));
    const assumptions = state.assumptions.map(a => ({ ...a, trace: M.trace(a.p / 100, pairs(a.id)) }));
    const effective = M.effective(belief.p, assumptions.map(a => a.trace.p));
    return { belief, assumptions, effective, brier: state.outcome === null ? null : M.brier(effective, state.outcome) };
  }

  // ---------------------------------------------------------------- the form
  const assumptionName = (a, i) => `Assumption ${i + 1}` + (a.text.trim() ? `: ${trunc(a.text.trim(), 48)}` : "");
  const trunc = (t, n) => (t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t);
  const quote = t => `“${t}”`;

  function syncInputs() {
    el.text.value = state.text;
    el.p.value = String(state.p);
    el.range.value = String(state.p);
    el.pLabel.textContent = state.assumptions.length ? "How sure are you, if its assumptions hold?" : "How sure are you?";
  }

  function renderAssumptions(focusId) {
    el.assumptions.replaceChildren(...state.assumptions.map((a, i) => {
      const textId = `${a.id}-text`, pId = `${a.id}-p`;
      return h("li", { class: "assumption", "data-id": a.id },
        h("div", { class: "field" },
          h("label", { for: textId }, `Assumption ${i + 1}`),
          h("input", { type: "text", id: textId, maxlength: "160", value: a.text,
                       placeholder: "Something that must be true for the belief to hold",
                       oninput: ev => { a.text = ev.target.value; commit(); renderAbout(); renderReadout(); } })),
        h("div", { class: "field inline" },
          h("label", { for: pId }, "How sure are you of it?"),
          h("span", { class: "num" },
            h("input", { type: "number", id: pId, min: "0", max: "100", step: "1", inputmode: "numeric", value: String(a.p),
                         oninput: ev => { const v = readPct(ev.target); if (v !== null) { a.p = v; commit(); renderReadout(); } },
                         onchange: ev => { ev.target.value = String(a.p); } }),
            h("span", { "aria-hidden": "true" }, "%")),
          h("button", { type: "button", class: "quiet", "aria-label": `Remove assumption ${i + 1}`, onclick: () => removeAssumption(a.id) }, "Remove")));
    }));
    el.addAssumption.disabled = state.assumptions.length >= MAX_ASSUMPTIONS;
    el.addAssumption.textContent = state.assumptions.length >= MAX_ASSUMPTIONS ? `Up to ${MAX_ASSUMPTIONS} assumptions` : "Add an assumption";
    el.pLabel.textContent = state.assumptions.length ? "How sure are you, if its assumptions hold?" : "How sure are you?";
    renderAbout();
    if (focusId) { const f = $(focusId); if (f) f.focus(); }
  }

  function renderAbout() {
    const keep = el.about.value;
    el.about.replaceChildren(h("option", { value: "belief" }, "The belief"),
      ...state.assumptions.map((a, i) => h("option", { value: a.id }, assumptionName(a, i))));
    el.about.value = [...el.about.options].some(o => o.value === keep) ? keep : "belief";
  }

  function renderEvidence() {
    const label = about => about === "belief" ? "the belief"
      : `assumption ${state.assumptions.findIndex(a => a.id === about) + 1}`;
    el.evidence.replaceChildren(...state.evidence.map((e, i) => h("li", { "data-id": e.id, class: e.direction },
      h("span", { class: "ev-head" },
        h("span", { class: "ev-sign", "aria-hidden": "true" }, e.direction === "supports" ? "+" : MINUS),
        `${e.direction === "supports" ? "Supports" : "Contradicts"} ${label(e.about)}, ${e.strength} `,
        h("span", { class: "mono" }, `(${e.direction === "supports" ? "×" : "÷"}${M.BF[e.strength]} on the odds)`)),
      e.note.trim() ? h("span", { class: "ev-note" }, quote(e.note.trim())) : null,
      h("button", { type: "button", class: "quiet", "aria-label": `Remove evidence ${i + 1}`, onclick: () => removeEvidence(e.id) }, "Remove"))));
    el.evidenceEmpty.hidden = state.evidence.length > 0;
    $("b-add").disabled = state.evidence.length >= MAX_EVIDENCE;
  }

  function readPct(input) {
    const v = Number(input.value);
    return input.value.trim() !== "" && Number.isInteger(v) && v >= 0 && v <= 100 ? v : null;
  }

  function removeAssumption(id) {
    const i = state.assumptions.findIndex(a => a.id === id);
    state.assumptions = state.assumptions.filter(a => a.id !== id);
    state.evidence = state.evidence.filter(e => e.about !== id);   // its evidence goes with it
    commit(); renderAssumptions(); renderEvidence(); renderReadout();
    const next = state.assumptions[Math.min(i, state.assumptions.length - 1)];
    (next ? $(`${next.id}-text`) : el.addAssumption).focus();
  }
  function removeEvidence(id) {
    const i = state.evidence.findIndex(e => e.id === id);
    state.evidence = state.evidence.filter(e => e.id !== id);
    commit(); renderEvidence(); renderReadout();
    const buttons = el.evidence.querySelectorAll("button");
    (buttons[Math.min(i, buttons.length - 1)] || $("b-add")).focus();
  }

  el.text.addEventListener("input", () => { state.text = el.text.value; commit(); renderReadout(); });
  el.p.addEventListener("input", () => { const v = readPct(el.p); if (v !== null) { state.p = v; el.range.value = String(v); commit(); renderReadout(); } });
  el.p.addEventListener("change", () => { el.p.value = String(state.p); });
  el.range.addEventListener("input", () => { state.p = Number(el.range.value); el.p.value = String(state.p); commit(); renderReadout(); });
  el.addAssumption.addEventListener("click", () => {
    if (state.assumptions.length >= MAX_ASSUMPTIONS) return;
    const id = `a${state.next++}`;
    state.assumptions.push({ id, text: "", p: 90 });
    commit(); renderAssumptions(`${id}-text`); renderReadout();
  });
  form.querySelectorAll("input[name=b-dir]").forEach(r => r.addEventListener("change", strengthLabels));
  function strengthLabels() {
    const against = form.querySelector("input[name=b-dir]:checked").value === "contradicts";
    form.querySelectorAll("[data-factor]").forEach(x => { x.textContent = `${against ? "÷" : "×"}${x.dataset.factor}`; });
  }
  form.addEventListener("submit", ev => {
    ev.preventDefault();
    if (state.evidence.length >= MAX_EVIDENCE) return;
    const direction = form.querySelector("input[name=b-dir]:checked")?.value;
    const strength = form.querySelector("input[name=b-str]:checked")?.value;
    if (!DIRECTIONS.includes(direction) || !STRENGTHS.includes(strength)) {
      el.error.hidden = false; el.error.textContent = "Choose a direction and a strength."; return;
    }
    el.error.hidden = true;
    state.evidence.push({ id: `e${state.next++}`, about: el.about.value, direction, strength, note: el.note.value.slice(0, 140) });
    el.note.value = "";
    commit(); renderEvidence(); renderReadout(true);
  });
  el.example.addEventListener("click", () => { state = EXAMPLE(); commit(); renderAll(); announce("Example loaded."); });
  el.reset.addEventListener("click", () => { state = blank(); commit(); renderAll(); el.text.focus(); });
  if (el.clearAll) el.clearAll.addEventListener("click", () => {
    saved.clear();
    if (window.AlterCalibration) window.AlterCalibration.reset();
    state = blank(); renderAll(); announce("Cleared: nothing from this page is stored in this browser now.");
  });

  // ---------------------------------------------------------------- the readout
  const live = h("p", { class: "sr-only", "aria-live": "polite" });
  const marks = { stated: h("i", { class: "mk stated" }), own: h("i", { class: "mk own" }), eff: h("i", { class: "mk eff" }) };
  const meter = h("div", { class: "meter", "aria-hidden": "true" },
    h("div", { class: "track" }), [0, 25, 50, 75, 100].map(v => h("span", { class: `tick t${v}` }, String(v))),
    marks.stated, marks.own, marks.eff);
  const legend = h("p", { class: "legend" });
  const body = h("div", { class: "readout-body" });
  el.readout.append(live, meter, legend, body);
  function announce(text) { live.textContent = text; }

  const ln = f => `ln ${f}`;
  function stepsFor(t, name) {
    const out = [h("li", {},
      h("p", { class: "what" }, `${name}: stated ${pct(t.p0, 0)}`,
        t.clamped ? h("span", { class: "fine" }, ` (kept inside 1–99%, so ${pct(t.stated, 0)})`) : null),
      h("p", { class: "math" }, `log-odds = ln(${t.stated.toFixed(2)} / ${(1 - t.stated).toFixed(2)}) = ${signed(t.prior, 6)}`))];
    t.steps.forEach((st, k) => {
      const ev = t.items[k];
      out.push(h("li", { class: st.direction },
        h("p", { class: "what" }, `${st.direction === "supports" ? "Supports" : "Contradicts"}, ${st.strength}: `,
          h("span", { class: "mono" }, `${st.direction === "supports" ? "×" : "÷"}${st.factor} on the odds`),
          ev && ev.note.trim() ? h("span", { class: "ev-note" }, ` ${quote(trunc(ev.note.trim(), 70))}`) : null),
        h("p", { class: "math" },
          `${st.direction === "supports" ? "+" : MINUS}${ln(st.factor)} = ${signed(st.weight, 6)} → log-odds ${signed(st.logOdds, 6)} → ${pct(st.p)}`)));
    });
    return out;
  }

  function prompts(c) {
    const b = state.text.trim() ? quote(trunc(state.text.trim(), 80)) : "this belief";
    const list = [`What would change your mind about ${b}?`];
    if (!c.assumptions.length) list.push(`What must be true for ${b} to hold? If something must, add it above as an assumption.`);
    else {
      const w = c.assumptions.reduce((m, a) => (a.trace.p < m.trace.p ? a : m));
      const name = w.text.trim() ? quote(trunc(w.text.trim(), 60)) : `assumption ${c.assumptions.indexOf(w) + 1}`;
      list.push(`What must be true for this to hold? The weakest assumption, ${name}, is at ${pct(w.trace.p, 1)}, and the belief can be no more likely than that.`);
    }
    if (state.p >= 95) list.push(`You started at ${state.p}%. When you have been this sure before, how often were you wrong?`);
    if (state.p <= 5) list.push(`You started at ${state.p}%. What would it take to move you at all?`);
    const own = state.evidence.filter(e => e.about === "belief");
    if (!state.evidence.length) list.push(`What have you already seen that bears on ${b}? Add it as evidence, and rate how strongly it points.`);
    else if (own.length >= 2 && own.every(e => e.direction === own[0].direction))
      list.push(`All your evidence on the belief points the same way. What would you expect to see if it were ${own[0].direction === "supports" ? "false" : "true"}?`);
    if (state.evidence.some(e => e.strength === "strong"))
      list.push("Strong means ten to one: you would be ten times as likely to see that evidence one way as the other. Would you?");
    if (c.assumptions.length && c.belief.p - c.effective >= 0.15)
      list.push(`On its own the belief is at ${pct(c.belief.p, 1)}; with its assumptions it is at ${pct(c.effective, 1)}. Which assumption would you check first?`);
    return list;
  }

  function place(mark, p) {
    mark.style.left = `${(p * 100).toFixed(3)}%`;
  }

  function renderReadout(changed) {
    const c = compute();
    const t = c.belief;
    t.items = state.evidence.filter(e => e.about === "belief");
    place(marks.stated, t.stated); place(marks.own, t.p); place(marks.eff, c.effective);
    marks.eff.hidden = !c.assumptions.length;
    legend.replaceChildren(
      h("span", {}, h("i", { class: "mk stated" }), ` Stated ${pct(t.stated, 0)}`),
      h("span", {}, h("i", { class: "mk own" }), ` Own ${pct(t.p)}`),
      c.assumptions.length ? h("span", {}, h("i", { class: "mk eff" }), ` With its assumptions ${pct(c.effective)}`) : null);

    const steps = stepsFor(t, "The belief");
    steps.push(h("li", { class: "total" },
      h("p", { class: "what" }, c.assumptions.length ? "Own probability, if its assumptions hold" : "Own probability"),
      h("p", { class: "math" }, `1 / (1 + e^(${signed(-t.logOdds, 6)})) = `,
        h("b", { "data-out": "own", "data-p": String(t.p) }, t.p.toFixed(6)), ` (${pct(t.p)})`,
        t.raw !== t.p ? h("span", { class: "fine" }, ` kept inside 0.1–99.9%: a belief never reaches certainty`) : null)));
    c.assumptions.forEach((a, i) => {
      const at = a.trace;
      at.items = state.evidence.filter(e => e.about === a.id);
      const sub = stepsFor(at, `Assumption ${i + 1}${a.text.trim() ? ` ${quote(trunc(a.text.trim(), 60))}` : ""}`);
      sub.push(h("li", { class: "total" },
        h("p", { class: "what" }, `Assumption ${i + 1} now`),
        h("p", { class: "math" }, h("b", { "data-out": "assumption", "data-id": a.id, "data-p": String(at.p) }, at.p.toFixed(6)),
          ` (${pct(at.p)})`)));
      steps.push(...sub);
    });
    steps.push(h("li", { class: "total eff" },
      h("p", { class: "what" }, c.assumptions.length
        ? "Effective probability: own × each assumption (each one necessary, and independent of the others)"
        : "Effective probability: no assumptions, so the same as its own"),
      h("p", { class: "math" },
        c.assumptions.length ? `${[t.p, ...c.assumptions.map(a => a.trace.p)].map(x => x.toFixed(6)).join(" × ")} = ` : "",
        h("b", { "data-out": "effective", "data-p": String(c.effective) }, c.effective.toFixed(6)), ` (${pct(c.effective)})`)));

    const resolve = h("div", { class: "resolve" },
      h("h4", {}, "Resolve it"),
      h("p", {}, "When you find out, record whether it held. The Brier score compares the effective probability with what happened."),
      h("div", { class: "row", role: "group", "aria-label": "Outcome" },
        h("button", { type: "button", "aria-pressed": String(state.outcome === 1), onclick: () => setOutcome(1) }, "It held"),
        h("button", { type: "button", "aria-pressed": String(state.outcome === 0), onclick: () => setOutcome(0) }, "It failed"),
        state.outcome !== null ? h("button", { type: "button", class: "quiet", onclick: () => setOutcome(null) }, "Clear the outcome") : null),
      c.brier === null ? h("p", { class: "fine" }, `If it held: (${c.effective.toFixed(6)} ${MINUS} 1)² = ${M.brier(c.effective, 1).toFixed(6)}. If it failed: (${c.effective.toFixed(6)} ${MINUS} 0)² = ${M.brier(c.effective, 0).toFixed(6)}.`)
        : h("p", { class: "brier" }, `Brier = (${c.effective.toFixed(6)} ${MINUS} ${state.outcome})² = `,
            h("b", { "data-out": "brier", "data-value": String(c.brier) }, c.brier.toFixed(6)),
            `. 0 would be full confidence in what happened; saying 50% scores 0.25 either way.`));

    body.replaceChildren(
      h("ol", { class: "steps" }, steps),
      h("div", { class: "prompts" },
        h("h4", {}, "Questions to ask yourself"),
        h("p", { class: "label" }, "Fixed templates, picked by simple rules from what you entered. No AI writes them."),
        h("ul", {}, prompts(c).map(q => h("li", {}, q)))),
      resolve);
    if (changed) announce(`Own probability ${pct(t.p)}` + (c.assumptions.length ? `, with its assumptions ${pct(c.effective)}.` : "."));
  }

  function setOutcome(o) {
    state.outcome = o; commit(); renderReadout();
    if (o !== null) announce(`Brier score ${M.brier(compute().effective, o).toFixed(4)}.`);
  }

  function renderAll() {
    syncInputs(); renderAssumptions(); renderEvidence(); renderReadout();
  }
  strengthLabels();
  renderAll();
})();
