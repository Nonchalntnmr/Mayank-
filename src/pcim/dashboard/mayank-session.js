// MAYANK session: the page as the second window onto the runtime the terminal uses (pcim/horizon).
// The terminal (`mayank`) and this page read and write one session log (/v1/mayank/session). A question asked in
// either lights the records it used in both; its claims carry the same verification states in both. The rules that
// rebuild the current turn from events are the terminal's (horizon/session.py); a test holds the two together.
// Nothing here is animated without an event: a record lights because an event names it.

export const STATES = ["pending", "sourced", "unsupported", "agreed", "disputed", "contested", "computed", "contradicted", "partial"];
export const GLYPH = { pending: "·", sourced: "●", unsupported: "○", agreed: "◐", disputed: "✕", contested: "◆", computed: "✓", contradicted: "≠", partial: "◔" };
export const WORD = { pending: "checking", sourced: "near your records", unsupported: "unsupported", agreed: "models agree",
                      disputed: "disputed", contested: "contested", computed: "computed and checked",
                      contradicted: "a record may say otherwise", partial: "partly in your records" };
const COLOUR = { pending: "var(--ink3)", sourced: "var(--ink)", unsupported: "var(--ink3)", agreed: "var(--cyan)",
                 disputed: "var(--rose)", contested: "var(--rose)", computed: "var(--ink)", contradicted: "var(--rose)", partial: "var(--ink3)" };

const OBJ_KEYS = ["plan", "status", "status_words", "error", "goal", "request", "readings", "outcomes", "criteria", "steps",
                  "assumed", "questions", "reasons", "yours", "missing", "unsupported", "served_by", "interaction", "parent",
                  "seconds", "cost_usd", "state", "outcomes_state", "completion", "contract", "running", "run_status",
                  "run_words", "pending", "project"];

export function blank() {
  return { origin: null, question: "", words: [], hits: [], about: 0, plan: null, checks: [], answer: null, claims: [],
           errors: [], done: false, seq: 0, halted: null, ambition: false, objective: null, learned: null };
}

export function reduce(t, ev) {
  const k = ev.kind;
  if (k === "intent") { t = blank(); Object.assign(t, { origin: ev.origin, question: ev.text || "", words: ev.words || [], seq: ev.seq || 0,
                                                         ambition: !!ev.ambition, read_as: ev.read_as ?? null }); }
  else if (k === "retrieve") { t.hits = ev.hits || []; t.about = ev.about || 0; }
  else if (k === "orchestrate") {
    if (ev.purpose) t.checks.push({ by: ev.chosen, purpose: ev.purpose, done: false });
    else { t.plan = { chosen: ev.chosen, fallbacks: ev.fallbacks || [], mode: ev.mode, tier: ev.tier, refused: ev.refused, why: ev.why ?? null,
                   for_you: ev.for_you ?? null, space: ev.space ?? null };
           if (ev.pinned) t.plan.pinned = ev.pinned; }
  }
  else if (k === "answer") t.answer = { interaction: ev.interaction, text: ev.text, served_by: ev.served_by, cost_usd: ev.cost_usd,
                                        sent: ev.sent || [], test_double: ev.test_double, withheld: ev.withheld, seconds: ev.seconds,
                                        status: ev.status ?? null, checks: ev.checks ?? null, follows: ev.follows ?? null };
  else if (k === "claims") t.claims = (ev.claims || []).map((c, i) => ({ i, text: c, state: "pending", evidence: [], method: "", history: [] }));
  else if (k === "verify") {
    const c = t.claims[ev.i];
    if (c) { c.state = ev.state || c.state; if (ev.evidence_detail != null) c.evidence = ev.evidence_detail || [];
             c.method = ev.method || c.method; c.history.push({ state: c.state, by: ev.method || "" }); }
  }
  else if (k === "correction") { const c = t.claims[ev.i]; if (c) c.correction = { by: ev.by, why: ev.why, text: ev.text }; }
  else if (k === "objective") { t.objective = {}; for (const x of OBJ_KEYS) t.objective[x] = ev[x] ?? null; }
  else if (k === "learned") { t.learned = {}; for (const x of ["interaction", "worked", "corrected", "reward", "before", "after", "what"]) t.learned[x] = ev[x] ?? null; }
  else if (k === "error") t.errors.push(ev.text || "");
  else if (k === "complete") { if (ev.purpose === "check") t.checks.forEach(c => { c.done = true; }); else t.done = true; }
  else if (k === "halt") t.halted = true;
  else if (k === "resume") t.halted = false;
  return t;
}

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

export function startSession({ api, S, R, $ }) {
  let turn = blank(), cursor = null, open = null, closed = false;
  const el = document.createElement("aside");
  el.className = "panel"; el.id = "session"; el.setAttribute("aria-live", "polite"); el.hidden = true;
  document.body.append(el);

  const light = (ids, v = 1) => {
    const m = S.model; if (!m) return;
    for (const id of ids || []) { const i = m.byId.get(id); if (i != null) S.act[i] = Math.max(S.act[i], v); }
  };

  function draw() {
    if (!turn.question || closed) { el.hidden = true; return; }
    el.hidden = false;
    const a = turn.answer, p = turn.plan;
    const from = turn.origin && turn.origin !== "cockpit" ? ` · asked in the ${esc(turn.origin)}` : "";
    const steps = [];
    if (turn.hits.length || p || a) steps.push(turn.about ? `${turn.about} of your records are about this` : "none of your records is about this");
    if (a) steps.push(`answered by ${esc(a.served_by)}${a.seconds != null ? ` in ${Number(a.seconds).toFixed(1)} s` : ""} · ${(a.sent || []).length} record(s) sent${a.follows && a.follows.turns ? ` · following on from ${a.follows.turns} earlier exchange${a.follows.turns === 1 ? "" : "s"}` : ""}${a.test_double ? " · a test double, not a model" : ""}`);
    if (a && a.follows) (a.follows.left_out || []).forEach(n => steps.push(esc(n)));
    if (turn.read_as) steps.push(`read as ${esc(turn.read_as)}: it continues the last calculation`);
    else if (p && p.refused) steps.push(`routing refused: ${esc(p.refused)}`);
    else if (p) steps.push(`routed to ${esc(p.chosen)}`);
    else if (!turn.done) steps.push("reading your records…");
    const counts = {}; turn.claims.forEach(c => { counts[c.state] = (counts[c.state] || 0) + 1; });
    let h = `<button class="x" aria-label="close" data-x>×</button><div class="caps">session${from}</div>`
      + `<h3 class="q">${esc(turn.question)}</h3>`
      + steps.map(s => `<div class="note">${s}</div>`).join("")
      + turn.errors.map(e => `<div class="note err">${esc(e)}</div>`).join("");
    if (turn.claims.length) {
      h += `<div class="caps" style="margin-top:14px">claims · ${Object.entries(counts).map(([k, n]) => `${n} ${WORD[k]}`).join(" · ")}</div><ol class="claims">`;
      for (const c of turn.claims) {
        h += `<li data-i="${c.i}" class="${open === c.i ? "open" : ""}" tabindex="0"><span class="g" style="color:${COLOUR[c.state]}">${GLYPH[c.state]}</span> ${esc(c.text)}`;
        if (c.correction) h += `<div class="corr">correction (${esc(c.correction.by)}): ${esc(c.correction.text || c.correction.why)}</div>`;
        if (open === c.i) {
          h += `<div class="ev"><div class="note">${esc(WORD[c.state])} · ${esc(c.method || "not checked yet")}</div>`;
          h += c.evidence.length ? c.evidence.map(e => `<div class="note">${e.conflict ? "◆ " : ""}${esc(e.kind)} · ${esc(e.label)} <span class="mono">${e.similarity != null ? "similarity " + Number(e.similarity).toFixed(2) : Number(e.relevance || 0).toFixed(2)}</span></div>`).join("")
                                 + `<div class="note">close in meaning is not the same as saying it: open a record to read it</div>`
                                 : `<div class="note">none of your records</div>`;
          h += `</div>`;
        }
        h += `</li>`;
      }
      h += `</ol>`;
      turn.checks.forEach(c => { h += `<div class="note">second model ${esc(c.by)}: ${c.done ? "done" : "checking…"}</div>`; });
    }
    el.innerHTML = h;
    el.querySelector("[data-x]").onclick = () => { closed = true; el.hidden = true; };
    el.querySelectorAll("li[data-i]").forEach(li => {
      const pick = () => { const i = +li.dataset.i; open = open === i ? null : i; const c = turn.claims[i];
                           if (c && open === i) light(c.evidence.map(e => e.id), 1); draw(); };
      li.onclick = pick; li.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
    });
  }

  function apply(ev) {
    const before = turn.seq;
    turn = reduce(turn, ev);
    if (ev.kind === "intent" && turn.seq !== before) { closed = false; open = null; }
    if (ev.kind === "retrieve") light((ev.hits || []).filter(x => x.about).map(x => x.id), 0.9);
    if (ev.kind === "answer") light(ev.sent, 1);
    if (ev.kind === "verify") light(ev.evidence, 0.8);
    if (ev.kind === "contradiction") light(ev.evidence, 1);
    if (["intent", "answer", "verify", "contradiction"].includes(ev.kind) && R && R.pulseWave) R.pulseWave(1, 0.6);
    draw();
  }

  (async function loop() {
    for (;;) {
      try {
        if (cursor == null) {   // start from now, but show the turn in progress (or the last one) once
          const r = await api(`/v1/mayank/session?after=0`);
          let i = r.events.length - 1;
          while (i >= 0 && r.events[i].kind !== "intent") i--;
          r.events.slice(Math.max(0, i)).forEach(e => { turn = reduce(turn, e); });
          cursor = r.cursor; draw();
        }
        const r = await api(`/v1/mayank/session?after=${cursor}&wait=20`);
        r.events.forEach(apply); cursor = r.cursor;
      } catch (err) {
        await new Promise(res => setTimeout(res, 3000));
      }
    }
  })();
  return { apply, get turn() { return turn; } };
}
