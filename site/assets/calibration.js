// "How calibrated are you?": 10 statements drawn at random from the 30 in statements.js. For each, the
// visitor says true or false and how sure they are (50 to 99%). Then: the Brier score, accuracy
// against mean confidence, and a reliability chart with the same data as a table.
// Everything runs in this page. Progress is kept only in this browser's localStorage, if allowed.
(function () {
  "use strict";
  const M = window.AlterMath, ALL = window.AlterStatements, U = window.AlterUI;
  const { h, s, pct, fixed } = U;
  const N = 10;
  const BY_ID = new Map(ALL.map(x => [x.id, x]));
  const saved = U.store("mayank-site.calibration.v1");

  function valid(v) {
    return !!v && Array.isArray(v.order) && v.order.length === N && new Set(v.order).size === N
      && v.order.every(id => BY_ID.has(id)) && Array.isArray(v.answers) && v.answers.length <= N
      && v.answers.every((a, i) => a && a.id === v.order[i] && typeof a.answer === "boolean"
                                   && M.LEVELS.includes(a.confidence))
      && typeof v.reviewing === "boolean" && (!v.reviewing || v.answers.length > 0);
  }

  function randomIndex(n) {   // uniform in [0, n)
    try {
      const u = new Uint32Array(1), limit = Math.floor(0x100000000 / n) * n;
      do { self.crypto.getRandomValues(u); } while (u[0] >= limit);
      return u[0] % n;
    } catch (_) {
      return Math.floor(Math.random() * n);
    }
  }
  function draw() {
    const ids = ALL.map(x => x.id);
    for (let i = ids.length - 1; i > 0; i--) {
      const j = randomIndex(i + 1);
      [ids[i], ids[j]] = [ids[j], ids[i]];
    }
    return ids.slice(0, N);
  }
  const fresh = () => ({ order: draw(), answers: [], reviewing: false });

  const quote = text => `“${text}”`;
  const p2 = p => p.toFixed(2);

  function mount(root) {
    const level = Math.min(6, Math.max(2, +(root.dataset.heading || 3)));
    const H = (k, attrs, ...kids) => h(`h${Math.min(6, level + k)}`, attrs, ...kids);
    const live = h("p", { class: "sr-only", "aria-live": "polite" });
    const stage = h("div", { class: "quiz-stage" });
    root.replaceChildren(live, stage);
    let state = saved.load();
    if (!valid(state)) state = fresh();

    function commit(next, focus) {
      state = next;
      saved.save(state);
      render(focus);
    }

    function render(focus) {
      if (state.reviewing) stage.replaceChildren(feedback());
      else if (state.answers.length < N) stage.replaceChildren(question());
      else stage.replaceChildren(results());
      root.dataset.state = state.reviewing ? "feedback" : state.answers.length < N ? "question" : "results";
      if (focus) {
        const el = stage.querySelector(focus);
        if (el) el.focus({ preventScroll: false });
      }
    }

    function counter(i) {
      return [
        h("p", { class: "q-n" }, `Statement ${i + 1} of ${N}`),
        h("div", { class: "pips", "aria-hidden": "true" },
          state.order.map((_, k) => h("i", { class: k < state.answers.length ? "done" : k === i ? "now" : "" }))),
      ];
    }

    function question() {
      const i = state.answers.length, st = BY_ID.get(state.order[i]);
      const error = h("p", { class: "error", role: "alert", hidden: true });
      const radio = (name, value, label, hint) =>
        h("label", {}, h("input", { type: "radio", name, value, "aria-label": hint || null }), h("span", {}, label));
      const form = h("form", { class: "q", novalidate: true, "data-id": st.id },
        counter(i),
        h("p", { class: "q-text", id: `q-text-${i}`, tabindex: "-1" }, quote(st.text)),
        h("fieldset", { class: "choice tf" },
          h("legend", {}, "True or false?"),
          h("div", { class: "opts" }, radio("tf", "true", "True"), radio("tf", "false", "False"))),
        h("fieldset", { class: "choice conf" },
          h("legend", {}, "How sure are you?"),
          h("div", { class: "opts" }, M.LEVELS.map(l => radio("conf", String(l), `${l}%`, `${l}% sure`))),
          h("p", { class: "hint" }, "50% is a coin flip. 99% means you would be astonished to be wrong.")),
        error,
        h("div", { class: "row" }, h("button", { type: "submit", class: "primary" }, "Lock in")));
      form.addEventListener("submit", ev => {
        ev.preventDefault();
        const tf = form.querySelector("input[name=tf]:checked"), conf = form.querySelector("input[name=conf]:checked");
        if (!tf || !conf) {
          error.hidden = false;
          error.textContent = !tf && !conf ? "Choose true or false, and how sure you are."
            : !tf ? "Choose true or false." : "Choose how sure you are.";
          form.querySelector(!tf ? "input[name=tf]" : "input[name=conf]").focus();
          return;
        }
        const answer = { id: st.id, answer: tf.value === "true", confidence: +conf.value };
        commit({ ...state, answers: [...state.answers, answer], reviewing: true }, "[data-next]");
        const it = M.scoreQuiz([{ truth: st.truth, ...answer }]).items[0];
        live.textContent = `${it.ok ? "Right." : "Wrong."} It is ${st.truth ? "true" : "false"}. ${st.why}`;
      });
      return form;
    }

    function feedback() {
      const i = state.answers.length - 1, a = state.answers[i], st = BY_ID.get(a.id);
      const it = M.scoreQuiz([{ truth: st.truth, ...a }]).items[0];
      const last = state.answers.length === N;
      return h("div", { class: "fb", "data-id": st.id },
        counter(i),
        h("p", { class: "q-text" }, quote(st.text)),
        h("p", { class: `verdict ${it.ok ? "ok" : "no"}` },
          h("strong", {}, it.ok ? "Right." : "Wrong."), ` It is ${st.truth ? "true" : "false"}.`),
        h("p", { class: "why" }, st.why),
        h("p", { class: "calc" },
          `You said ${a.answer ? "true" : "false"} at ${a.confidence}%, so the probability you gave that it is true is ${p2(it.pTrue)}. `,
          h("span", { class: "mono" }, `Brier = (${p2(it.pTrue)} ${U.MINUS} ${st.truth ? 1 : 0})² = ${it.brier.toFixed(3)}`)),
        h("p", { class: "src" }, h("a", { href: st.source, target: "_blank", rel: "noopener noreferrer" }, "Source"),
          h("span", { class: "fine" }, ` (${new URL(st.source).hostname.replace(/^www\./, "")})`)),
        h("div", { class: "row" },
          h("button", { type: "button", class: "primary", "data-next": "", onclick: () =>
            commit({ ...state, reviewing: false }, last ? "[data-results]" : ".q-text") },
            last ? "See your score" : "Next statement")));
    }

    function verdict(r) {
      const gap = r.gap * 100, mean = pct(r.meanConfidence, 1), acc = pct(r.accuracy, 0);
      const pts = `${Math.abs(gap).toFixed(1).replace(/\.0$/, "")} points`;
      if (Math.abs(gap) <= 5) return [h("strong", {}, "About right."), ` Your confidence averaged ${mean} and you were right ${acc} of the time: within 5 points.`];
      if (gap > 0) return [h("strong", {}, `Overconfident by ${pts}.`), ` Your confidence averaged ${mean}, but you were right ${acc} of the time.`];
      return [h("strong", {}, `Underconfident by ${pts}.`), ` Your confidence averaged ${mean}, and you were right ${acc} of the time.`];
    }

    function chart(r) {
      // x: stated confidence 50..100; y: share right 0..100. Points sit on the diagonal when calibrated.
      const W = 340, Hh = 250, L = 46, R = 14, T = 14, B = 44;
      const x = v => L + (v - 50) / 50 * (W - L - R), y = v => T + (100 - v) / 100 * (Hh - T - B);
      const desc = r.bins.map(b => `at ${b.level}%, ${b.right} of ${b.n} right`).join("; ");
      return s("svg", { class: "chart", viewBox: `0 0 ${W} ${Hh}`, role: "img", "aria-labelledby": "rel-title rel-desc" },
        s("title", { id: "rel-title" }, "Reliability chart"),
        s("desc", { id: "rel-desc" }, `Each point is a confidence level you used, placed at the share of those answers you got right: ${desc}. A calibrated answerer's points sit on the diagonal.`),
        [0, 25, 50, 75, 100].map(v => [
          s("line", { class: "grid", x1: L, x2: W - R, y1: y(v), y2: y(v) }),
          s("text", { class: "tick", x: L - 8, y: y(v) + 4, "text-anchor": "end" }, String(v)),
        ]),
        M.LEVELS.map(v => [
          s("line", { class: "grid", x1: x(v), x2: x(v), y1: T, y2: Hh - B }),
          s("text", { class: "tick", x: x(v), y: Hh - B + 16, "text-anchor": "middle" }, String(v)),
        ]),
        s("line", { class: "diag", x1: x(50), y1: y(50), x2: x(100), y2: y(100) }),
        s("text", { class: "note", x: x(57), y: y(57) - 6, "text-anchor": "start",
                    transform: `rotate(${(Math.atan2(y(100) - y(50), x(100) - x(50)) * 180 / Math.PI).toFixed(2)} ${x(57)} ${y(57) - 6})` },
          "calibrated"),
        r.bins.map(b => {
          const cx = x(b.level), cy = y(b.rate * 100), rr = 3.5 + 2 * Math.sqrt(b.n);
          const above = cy - rr - 6 > T + 8;
          return [
            s("circle", { class: "pt", cx, cy, r: rr }),
            s("text", { class: "lbl", x: cx, y: above ? cy - rr - 6 : cy + rr + 14, "text-anchor": "middle" }, `${b.right}/${b.n}`),
          ];
        }),
        s("text", { class: "axis", x: (L + W - R) / 2, y: Hh - 6, "text-anchor": "middle" }, "Your confidence (%)"),
        s("text", { class: "axis", x: 12, y: (T + Hh - B) / 2, "text-anchor": "middle", transform: `rotate(-90 12 ${(T + Hh - B) / 2})` }, "Share right (%)"));
    }

    function table(r) {
      return h("table", { class: "data" },
        h("caption", {}, "Your answers by confidence level"),
        h("thead", {}, h("tr", {}, ["Confidence", "Answers", "Right", "Share right"].map(t => h("th", { scope: "col" }, t)))),
        h("tbody", {}, r.bins.map(b => h("tr", { "data-level": b.level },
          h("th", { scope: "row" }, `${b.level}%`), h("td", {}, String(b.n)), h("td", {}, String(b.right)),
          h("td", {}, pct(b.rate, 0))))),
        h("tfoot", {}, h("tr", {}, h("th", { scope: "row" }, "All"), h("td", {}, String(r.n)), h("td", {}, String(r.right)),
          h("td", {}, pct(r.accuracy, 0)))));
    }

    function results() {
      const answers = state.answers.map(a => ({ truth: BY_ID.get(a.id).truth, answer: a.answer, confidence: a.confidence }));
      const r = M.scoreQuiz(answers);
      const kpi = (label, value, attrs, sub) =>
        h("div", { class: "kpi" }, h("dt", {}, label), h("dd", { class: "big", ...attrs }, value), h("dd", { class: "sub" }, sub));
      return h("div", { class: "res" },
        H(0, { class: "res-title", tabindex: "-1", "data-results": "" }, "Your score"),
        h("dl", { class: "kpis" },
          kpi("Brier score", r.brier.toFixed(3), { "data-brier": r.brier }, "0 is perfect. Saying 50% to everything scores 0.250."),
          kpi("Right", pct(r.accuracy, 0), { "data-accuracy": r.accuracy }, `${r.right} of ${r.n} statements`),
          kpi("Mean confidence", pct(r.meanConfidence, 1), { "data-confidence": r.meanConfidence }, "the share you expected to get right")),
        h("p", { class: "verdict", "data-gap": r.gap }, verdict(r)),
        h("figure", { class: "figure" }, chart(r),
          h("figcaption", {}, "Each point is a confidence level you used. Below the diagonal, you were more sure than right; above it, less. The label is right / answers.")),
        h("details", { class: "table-alt" }, h("summary", {}, "The chart's data as a table"), table(r)),
        H(1, {}, "What it means"),
        h("ul", { class: "plain" },
          h("li", {}, "The Brier score is the average of ", h("span", { class: "mono" }, "(p − outcome)²"),
            " over your answers. ", h("span", { class: "mono" }, "p"), " is the probability you gave that the statement is true; the outcome is 1 if it is true and 0 if not. Lower is better. A confident wrong answer costs the most: 99% on the wrong side scores 0.980."),
          h("li", {}, "Calibration asks whether your confidence matches your hit rate. Of the things you put at 80%, about 80% should turn out right."),
          h("li", {}, "Ten answers is a small sample: one answer moves your accuracy by 10 points. Read this as a hint, not a verdict.")),
        h("p", { class: "mayank" },
          h("strong", {}, "MAYANK keeps this score on your own beliefs and tests, over time."), " ",
          h("span", { class: "tag" }, "Built"), " ",
          "In ALTER, on your own machine, the same score is kept for the beliefs you resolve, the predictions you make on your goals, and how sure you said you were in self-tests, beside the score of ALTER's challenger. The human pilot has not run."),
        h("p", { class: "fine" }, "A demonstration with fixed questions: the same 30 checked statements for everyone, 10 drawn at random. Nothing was sent anywhere."),
        h("div", { class: "row" },
          h("button", { type: "button", onclick: () => commit(fresh(), ".q-text") }, "Take it again"),
          h("a", { class: "button", href: "#ms-belief" }, "Watch a belief update")));
    }

    render();
    return { reset() { saved.clear(); state = fresh(); render(); } };
  }

  const mounted = [...document.querySelectorAll("[data-calibration]")].map(mount);
  window.AlterCalibration = Object.freeze({ reset() { mounted.forEach(m => m.reset()); } });
})();
