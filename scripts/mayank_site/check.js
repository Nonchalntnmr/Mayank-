// check.html: is a paper in your reference list retracted? Everything runs in the visitor's browser. The DOIs found
// in the pasted text go straight to Crossref's public API (api.crossref.org, which carries the Retraction Watch
// database); nothing goes to this site, nothing is stored, no key or e-mail is sent.
//
// extractDois / normalize / verdict follow src/pcim/retractions.py rule for rule
// (tests/test_check_page.py runs both on the same texts).
(function (root) {
  "use strict";
  const API = "https://api.crossref.org/works";
  const BATCH = 40, PAUSE_MS = 1100, MAX_DOIS = 2000;
  const STATUS = { retraction: "retracted", withdrawal: "retracted", removal: "retracted",
    expression_of_concern: "concern", correction: "corrected", erratum: "corrected", corrigendum: "corrected" };
  const RANK = { retracted: 3, concern: 2, corrected: 1 };
  const DOI = /\b(10\.\d{4,9}\/[^\s"'<>\][{}|\\^`]+)/gi;
  const TRAIL = ".,;:)";
  const count = (s, c) => s.split(c).length - 1;

  function normalize(doi) {
    let d = String(doi || "").trim();
    d = d.replace(/^(?:https?:\/\/)?(?:dx\.)?doi\.org\//i, "").replace(/^doi:\s*/i, "");
    while (d && TRAIL.includes(d[d.length - 1])) {
      if (d[d.length - 1] === ")" && count(d, "(") >= count(d, ")")) break;   // 10.1016/S0140-6736(97)11096-0
      d = d.slice(0, -1);
    }
    return d.toLowerCase();
  }

  function extractDois(text) {
    let t = String(text || "").replace(/\r\n?/g, "\n");
    t = t.replace(/\b(10\.\d*)-\n([\d/])/g, "$1$2");            // broken in the prefix: "10.274-" / "1/4740"
    t = t.replace(/(10\.\d{4,9}\/\S*?)-\n(\S)/g, "$1$2");        // broken after the "/"
    const out = new Set();
    for (const m of t.matchAll(DOI)) { const d = normalize(m[1]); if (d) out.add(d); }
    return out;
  }

  function verdict(item) {
    const notices = [];
    for (const u of item["updated-by"] || []) {
      const st = STATUS[String(u.type || "").toLowerCase()];
      if (!st) continue;
      const parts = ((u.updated || {})["date-parts"] || [[]])[0] || [];
      const date = parts.map((x, i) => (i ? String(x).padStart(2, "0") : String(x))).join("-");
      notices.push({ status: st, type: u.type, label: u.label || u.type, notice: normalize(u.DOI || ""), date, source: u.source || "" });
    }
    if (!notices.length) return null;
    notices.sort((a, b) => RANK[b.status] - RANK[a.status] || (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
    const seen = new Set(), uniq = [];
    for (const n of notices) {
      const key = n.type + " " + n.notice;
      if (seen.has(key)) continue;                                // Retraction Watch and the publisher, same notice
      seen.add(key);
      uniq.push({ ...n, sources: [...new Set(notices.filter(m => m.type + " " + m.notice === key).map(m => m.source))].sort() });
    }
    return { status: uniq[0].status, notices: uniq, title: String(((item.title || [""])[0]) || "").split(/\s+/).join(" ").trim() };
  }

  function batchUrl(dois) {
    const q = new URLSearchParams({ filter: dois.map(d => "doi:" + d).join(","), rows: String(dois.length), select: "DOI,title,updated-by" });
    return API + "?" + q.toString();
  }

  const api = { normalize, extractDois, verdict, batchUrl, BATCH, MAX_DOIS };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.ALTER_CHECK = api;

  // ---------------------------------------------------------------- the page
  const $ = s => document.querySelector(s);
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const WORD = { retracted: "Retracted", concern: "Expression of concern", corrected: "Corrected" };
  let running = false;

  async function run() {
    if (running) return;
    const all = [...extractDois($("#refs").value)].sort();
    const out = $("#out"), status = $("#status");
    out.innerHTML = "";
    if (!all.length) { status.textContent = "No DOI found. Paste a reference list with DOIs (10.xxxx/…), or DOIs one per line."; return; }
    const dois = all.slice(0, MAX_DOIS);
    running = true; $("#run").disabled = true;
    const found = {}; let checked = 0, problem = "";
    try {
      for (let i = 0; i < dois.length; i += BATCH) {
        status.textContent = `Asking Crossref about ${dois.length} DOI${dois.length === 1 ? "" : "s"}… ${checked} checked`;
        if (i) await sleep(PAUSE_MS);                              // Crossref's public pool: one request a second
        const chunk = dois.slice(i, i + BATCH);
        let r = await fetch(batchUrl(chunk), { headers: { Accept: "application/json" }, credentials: "omit", referrerPolicy: "no-referrer" });
        if (r.status === 429) { await sleep(5000); r = await fetch(batchUrl(chunk), { headers: { Accept: "application/json" }, credentials: "omit", referrerPolicy: "no-referrer" }); }
        if (!r.ok) throw new Error("Crossref answered " + r.status);
        const data = await r.json();
        for (const item of (data.message || {}).items || []) { const v = verdict(item); if (v) found[normalize(item.DOI || "")] = v; }
        checked += chunk.length;
      }
    } catch (e) {
      problem = `Crossref could not be reached (${esc(e.message || e)}); ${dois.length - checked} not checked. Try again in a minute.`;
    }
    running = false; $("#run").disabled = false;
    const papers = Object.entries(found).sort((a, b) => RANK[b[1].status] - RANK[a[1].status] || (a[0] < b[0] ? -1 : 1));
    const n = s => papers.filter(p => p[1].status === s).length;
    status.innerHTML = `Checked ${checked} of ${all.length} DOI${all.length === 1 ? "" : "s"} with Crossref: ` +
      `<b>${n("retracted")} retracted</b>, ${n("concern")} under an expression of concern, ${n("corrected")} corrected.` +
      (all.length > MAX_DOIS ? ` Only the first ${MAX_DOIS} were checked.` : "") + (problem ? ` <span class="warn">${problem}</span>` : "");
    out.innerHTML = papers.map(([doi, v]) => {
      const nt = v.notices[0];
      return `<li class="${v.status}"><span class="tag">${WORD[v.status]}</span> <span class="t">${esc(v.title || doi)}</span>` +
        `<span class="m"><a href="https://doi.org/${esc(doi)}" rel="noopener noreferrer" target="_blank">${esc(doi)}</a> · ${esc(nt.label)} ${esc(nt.date)}` +
        (nt.notice ? ` · <a href="https://doi.org/${esc(nt.notice)}" rel="noopener noreferrer" target="_blank">the notice</a>` : "") +
        (nt.sources.length ? ` · reported by ${esc(nt.sources.join(" and "))}` : "") + `</span></li>`;
    }).join("") || (checked ? `<li class="clean">None of the ${checked} checked is retracted, corrected or under an expression of concern.</li>` : "");
    out.focus();
  }

  function count_() {
    const k = extractDois($("#refs").value).size;
    $("#found").textContent = k ? `${k} DOI${k === 1 ? "" : "s"} found` : "";
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("#run").addEventListener("click", run);
    $("#refs").addEventListener("input", count_);
    $("#refs").addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(); });
    $("#example").addEventListener("click", e => {
      e.preventDefault();
      $("#refs").value = $("#example-refs").textContent.trim(); count_(); $("#refs").focus();
    });
    window.__check = { ready: true, extract: t => [...extractDois(t)].sort() };
  });
})(typeof window !== "undefined" ? window : globalThis);
