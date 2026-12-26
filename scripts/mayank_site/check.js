// check.html: is a paper in your reference list retracted? Everything runs in the visitor's browser. The DOIs found
// in the pasted text, and the text of each reference that carries no DOI, go straight to Crossref's public API
// (api.crossref.org, which carries the Retraction Watch database); nothing goes to this site, nothing is stored, no
// key or e-mail is sent.
//
// extractDois / normalize / verdict follow src/pcim/retractions.py rule for rule
// (tests/test_check_page.py runs both on the same texts).
//
// A reference without a DOI is looked up with Crossref's bibliographic search, and a candidate is accepted only when
// matchRef's rules hold (the title is in the reference, the first author and the year agree, it is not a notice).
// The page says "matched by title" on each such result, so the visitor checks it is the paper they meant.
// experiments/retractions/TITLES_PROTOCOL.md measures these rules (titles.cjs runs this file's own code).
(function (root) {
  "use strict";
  const API = "https://api.crossref.org/works";
  const BATCH = 40, PAUSE_MS = 1100, MAX_DOIS = 2000, MAX_LOOKUPS = 150;
  const STATUS = { __proto__: null, retraction: "retracted", withdrawal: "retracted", removal: "retracted",
    expression_of_concern: "concern", correction: "corrected", erratum: "corrected", corrigendum: "corrected" };
  const RANK = { retracted: 3, concern: 2, corrected: 1 };
  const DOI = /\b(10\.\d{4,9}\/[^\s"'<>\][{}|\\^`]+)/gi;
  const TRAIL = ".,;:)";
  const OPTS = { headers: { Accept: "application/json" }, credentials: "omit", referrerPolicy: "no-referrer" };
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

  // DOIs asked about that Crossref did not return: a typo, or a DOI another agency registered (DataCite: arXiv, Zenodo).
  function missingDois(asked, items) {
    const got = new Set((items || []).map(i => normalize(i.DOI || "")));
    return asked.filter(d => !got.has(d));
  }

  // ---------------------------------------------------------------- references without a DOI
  // One reference per entry: BibTeX entries, RIS records, "[n]" or "n." numbering, blank-line paragraphs, else lines.
  function splitRefs(text) {
    let t = String(text || "").replace(/\r\n?/g, "\n");
    let parts;
    if (/^\s*@\w+\s*[{(]/m.test(t)) parts = t.split(/\n(?=\s*@\w+\s*[{(])/);
    else if (/^TY {2}- /m.test(t)) parts = t.split(/^ER {2}-.*$/m);
    else if ((t.match(/(?:^|\n)\s*\[\d{1,4}\]/g) || []).length >= 2) parts = t.split(/\n?(?=\s*\[\d{1,4}\])/);
    else if ((t.match(/(?:^|\n)\s*\d{1,4}[.)]\s/g) || []).length >= 2) parts = t.split(/\n(?=\s*\d{1,4}[.)]\s)/);
    else if (/\n\s*\n/.test(t)) parts = t.split(/\n\s*\n/);
    else parts = t.split("\n");
    return parts.map(p => p.replace(/-\n/g, "-").replace(/\s+/g, " ").trim()).filter(Boolean);
  }

  const KEEP = new Set(["author", "title", "journal", "journaltitle", "booktitle", "year", "date", "volume", "number", "pages"]);
  // The values of the BibTeX fields that name a paper. A value is {…} with braces balanced, "…", or a bare word.
  function bibFields(s) {
    const out = [], name = /([a-z][\w-]*)\s*=\s*/giy;
    for (let i = 0; i < s.length;) {
      name.lastIndex = i;
      const m = name.exec(s);
      if (!m) { i++; continue; }
      let j = name.lastIndex, k = j, depth = 0;
      if (s[j] === "{") { do { if (s[k] === "{") depth++; else if (s[k] === "}") depth--; k++; } while (k < s.length && depth); }
      else if (s[j] === '"') { k = s.indexOf('"', j + 1); k = k < 0 ? s.length : k + 1; }
      else while (k < s.length && !/[,}\s]/.test(s[k])) k++;
      if (KEEP.has(m[1].toLowerCase())) out.push(s.slice(j, k).replace(/^"|"$/g, ""));
      i = k;
    }
    return out.join(", ");
  }

  // The text sent to the search: numbering, BibTeX/RIS field names, braces and links removed.
  function cleanRef(ref) {
    let s = String(ref || "");
    // Only what names the paper is sent: a library's own notes, abstracts and file paths stay on this page.
    if (/^\s*@\w+\s*[{(]/.test(s)) s = bibFields(s.replace(/^\s*@\w+\s*[{(][^,]*,/, ""));
    if (/^\s*TY\s{1,2}-\s/.test(s)) s = s.split(/(?:^|\s)(?=[A-Z][A-Z0-9]\s{1,2}-\s)/)
      .filter(x => /^(?:AU|A1|TI|T1|PY|Y1|JO|JF|JA|T2|VL|IS|SP|EP)\s/.test(x)).map(x => x.replace(/^[A-Z][A-Z0-9]\s{1,2}-\s/, "")).join(" ");
    s = s.replace(/^\s*(?:\[\d{1,4}\]|\d{1,4}[.)])\s*/, "").replace(/https?:\/\/\S+/g, " ").replace(/[{}]/g, "");
    return s.replace(/\s+/g, " ").trim().slice(0, 400);
  }

  // A reference worth a lookup: no DOI, at least 25 characters and 4 words.
  const looksLikeRef = r => extractDois(r).size === 0 && cleanRef(r).length >= 25 && (cleanRef(r).match(/\p{L}{2,}/gu) || []).length >= 4;

  const STOP = new Set("a an the of and or in on for to with by at from as is are its into via de la le et".split(" "));
  const words = s => String(s || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/<[^>]+>/g, "").split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  // The paper itself, renamed by its publisher ("RETRACTED: …"; IEEE: "Notice of Retraction: …", same DOI).
  // Hindawi titles its notices the same way ("Retracted: …"), so a renamed title counts only with a notice of its own.
  const RENAMED = /^\s*(?:\[\s*(?:retracted|withdrawn)\s*\]|(?:retracted|withdrawn)(?:\s+article)?\s*[:\-–—.]|notice\s+of\s+retraction\b\s*[:\-–—.]?)\s*/i;
  const NOTICE = /^\s*(?:notice\s+of\s+(?:retraction|concern)|(?:retraction|correction|erratum|corrigendum|withdrawal|expression\s+of\s+concern)(?:\s+(?:note|notice))?(?:\s+(?:to|for|on|of))?\s*[:\-–—.]|(?:retraction|correction|erratum)\s+(?:note|notice)\s+(?:to|for)\b)/i;

  function candidateYear(item) {
    for (const k of ["issued", "published-print", "published-online"]) {
      const y = (((item[k] || {})["date-parts"] || [[]])[0] || [])[0];
      if (y) return Number(y);
    }
    return null;
  }

  function contains(hay, needle) {
    outer: for (let i = 0; i + needle.length <= hay.length; i++) {
      for (let j = 0; j < needle.length; j++) if (hay[i + j] !== needle[j]) continue outer;
      return true;
    }
    return false;
  }

  // Why a candidate is refused, or "" when it is accepted.
  function refuse(ref, item) {
    const raw = String(((item.title || [""])[0]) || "");
    // a notice has no notice of its own; a paper renamed "RETRACTED:" or "Notice of Retraction" is updated by one
    if ((NOTICE.test(raw) || RENAMED.test(raw)) && !(item["updated-by"] || []).some(u => STATUS[String(u.type || "").toLowerCase()])) return "notice";
    const title = words(raw.replace(RENAMED, "")), sig = title.filter(w => !STOP.has(w));
    if (sig.length < 3) return "title too short";
    const rw = words(ref), have = new Set(rw);
    if (sig.filter(w => have.has(w)).length / sig.length < 0.9) return "title not in the reference";
    if (sig.length < 6 && !contains(rw, title)) return "short title not in the reference as written";
    const cy = candidateYear(item), years = (String(ref).match(/\b(?:1[89]\d\d|20\d\d)\b/g) || []).map(Number);
    if (cy && years.length && !years.some(y => Math.abs(y - cy) <= 1)) return "year";
    const first = (item.author || []).find(a => a.family || a.name);
    if (first && first.family && !words(first.family).every(w => have.has(w))) return "first author";
    if (!first && !contains(rw, title)) return "no author, title not in the reference as written";
    return "";
  }

  function matchRef(ref, items) {
    for (const item of items || []) if (!refuse(ref, item)) return item;
    return null;
  }

  function searchUrl(ref) {
    const q = new URLSearchParams({ "query.bibliographic": cleanRef(ref), rows: "3", select: "DOI,title,author,issued,type,updated-by" });
    return API + "?" + q.toString();
  }

  // Crossref's public pool allows one request a second, one at a time; a 429 waits and tries once more.
  async function get(url, f, sleep) {
    f = f || fetch;
    let r = await f(url, OPTS);
    if (r.status === 429) { await sleep(5000); r = await f(url, OPTS); }
    if (!r.ok) throw new Error("Crossref answered " + r.status);
    return ((await r.json()).message || {}).items || [];
  }

  async function lookupRef(ref, f, sleep) {
    const item = matchRef(ref, await get(searchUrl(ref), f, sleep));
    if (!item) return null;
    return { doi: normalize(item.DOI || ""), title: String(((item.title || [""])[0]) || "").split(/\s+/).join(" ").trim(), verdict: verdict(item) };
  }

  const shownTitle = t => String(t || "").replace(RENAMED, "");
  const WORD = { retracted: "Retracted", concern: "Expression of concern", corrected: "Corrected" };

  // The plain-text summary the "copy the results" button puts on the clipboard.
  function summaryText(r, site) {
    const n = s => r.papers.filter(p => p.v.status === s).length;
    const lines = [`Checked for retractions with Crossref and Retraction Watch: ${site}`,
      `${r.checked} of ${r.total} references checked: ${n("retracted")} retracted, ${n("concern")} under an expression of concern, ${n("corrected")} corrected` +
      (r.total - r.checked ? `; ${r.total - r.checked} not checked.` : ".")];
    if (r.papers.length) lines.push("");
    for (const p of r.papers) {
      const nt = p.v.notices[0];
      lines.push(`${WORD[p.v.status]}: ${shownTitle(p.v.title) || p.doi} (https://doi.org/${p.doi})` +
        `${p.by === "title" ? " [matched by title]" : ""}; ${nt.label} ${nt.date}${nt.notice ? `, notice https://doi.org/${nt.notice}` : ""}`);
    }
    return lines.join("\n");
  }

  const api = { normalize, extractDois, verdict, batchUrl, missingDois, splitRefs, cleanRef, looksLikeRef, refuse, matchRef,
    searchUrl, lookupRef, summaryText, shownTitle, RENAMED, BATCH, MAX_DOIS, MAX_LOOKUPS, PAUSE_MS };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.ALTER_CHECK = api;

  // ---------------------------------------------------------------- the page
  const $ = s => document.querySelector(s);
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plural = (k, one, many) => `${k} ${k === 1 ? one : (many || one + "s")}`;
  let running = false, last = null;

  function parse(text) {
    const dois = [...extractDois(text)].sort();
    const refs = splitRefs(text).filter(looksLikeRef);
    return { dois, refs };
  }

  async function run() {
    if (running) return;
    const { dois: allDois, refs: allRefs } = parse($("#refs").value);
    const out = $("#out"), status = $("#status");
    out.innerHTML = ""; $("#copy").hidden = true; last = null;
    if (!allDois.length && !allRefs.length) {
      status.textContent = "No reference found. Paste a reference list (with or without DOIs), DOIs one per line, or open a .bib or .ris file.";
      return;
    }
    const dois = allDois.slice(0, MAX_DOIS), refs = allRefs.slice(0, MAX_LOOKUPS);
    const total = allDois.length + allRefs.length;
    running = true; $("#run").disabled = true;
    const found = new Map(), missing = [], unmatched = [];
    let asked = 0, matched = 0, problem = "", first = true;
    const pace = async () => { if (!first) await sleep(PAUSE_MS); first = false; };   // one request a second
    try {
      for (let i = 0; i < dois.length; i += BATCH) {
        status.textContent = `Asking Crossref about ${plural(dois.length, "DOI")}… ${i} done`;
        await pace();
        const chunk = dois.slice(i, i + BATCH), items = await get(batchUrl(chunk), null, sleep);
        for (const item of items) { const v = verdict(item); if (v) found.set(normalize(item.DOI || ""), { v, by: "doi" }); }
        missing.push(...missingDois(chunk, items));
        asked += chunk.length;
      }
      for (let i = 0; i < refs.length; i++) {
        status.textContent = `Looking up ${plural(refs.length, "reference")} without a DOI by title… ${i} of ${refs.length}` +
          (refs.length - i > 3 ? ` (about ${Math.ceil((refs.length - i) * PAUSE_MS / 1000)} s left)` : "");
        await pace();
        const hit = await lookupRef(refs[i], null, sleep);
        if (!hit) { unmatched.push(refs[i]); continue; }
        matched++;
        if (hit.verdict && !found.has(hit.doi)) found.set(hit.doi, { v: hit.verdict, by: "title", ref: refs[i] });
      }
    } catch (e) {
      problem = `Crossref could not be reached (${esc(e.message || e)}). Try again in a minute.`;
    }
    running = false; $("#run").disabled = false;
    const papers = [...found.entries()].map(([doi, x]) => ({ doi, ...x }))
      .sort((a, b) => RANK[b.v.status] - RANK[a.v.status] || (a.doi < b.doi ? -1 : 1));
    const checked = asked - missing.length + matched;
    const n = s => papers.filter(p => p.v.status === s).length;
    const notChecked = total - checked;
    status.innerHTML = `Checked ${checked} of ${plural(total, "reference")} with Crossref: ` +
      `<b>${n("retracted")} retracted</b>, ${n("concern")} under an expression of concern, ${n("corrected")} corrected.` +
      (matched ? ` ${matched} of them had no DOI and ${matched === 1 ? "was" : "were"} matched by title.` : "") +
      (notChecked ? ` <span class="warn">${notChecked} not checked (listed below).</span>` : "") +
      (problem ? ` <span class="warn">${problem}</span>` : "");
    const rows = papers.map(p => {
      const nt = p.v.notices[0];
      return `<li class="${p.v.status}"><span class="tag">${WORD[p.v.status]}</span> <span class="t">${esc(shownTitle(p.v.title) || p.doi)}</span>` +
        `<span class="m"><a href="https://doi.org/${esc(p.doi)}" rel="noopener noreferrer" target="_blank">${esc(p.doi)}</a>` +
        (p.by === "title" ? ` · <span class="by">matched by title: check it is the paper you cite</span>` : "") +
        ` · ${esc(nt.label)} ${esc(nt.date)}` +
        (nt.notice ? ` · <a href="https://doi.org/${esc(nt.notice)}" rel="noopener noreferrer" target="_blank">the notice</a>` : "") +
        (nt.sources.length ? ` · reported by ${esc(nt.sources.join(" and "))}` : "") + `</span></li>`;
    });
    if (!papers.length && checked) rows.push(`<li class="clean">None of the ${checked} checked is retracted, corrected or under an expression of concern.</li>`);
    const skipped = [
      ...missing.map(d => `<li class="skip"><span class="tag">Not in Crossref</span> <span class="t">${esc(d)}</span>` +
        `<span class="m">a typo, or a DOI registered elsewhere (arXiv, Zenodo and other DataCite DOIs are not covered)</span></li>`),
      ...unmatched.map(r => `<li class="skip"><span class="tag">No sure match</span> <span class="t">${esc(r.length > 160 ? r.slice(0, 157) + "…" : r)}</span>` +
        `<span class="m">no Crossref record whose title, first author and year all agree with this reference</span></li>`),
      ...(allDois.length > dois.length ? [`<li class="skip">Only the first ${MAX_DOIS} DOIs were checked.</li>`] : []),
      ...(allRefs.length > refs.length ? [`<li class="skip">Only the first ${MAX_LOOKUPS} references without a DOI were looked up.</li>`] : []),
    ];
    if (skipped.length && !problem) rows.push(`<li class="head">Not checked</li>`, ...skipped);
    out.innerHTML = rows.join("");
    last = { checked, total, papers };
    $("#copy").hidden = !checked;
    out.focus();
  }

  function showCount() {
    const { dois, refs } = parse($("#refs").value);
    const parts = [dois.length ? plural(dois.length, "DOI") : "", refs.length ? `${plural(refs.length, "reference")} without one` : ""].filter(Boolean);
    $("#found").textContent = parts.length ? parts.join(" and ") + " found" + (refs.length > 3 ? ` (about ${Math.ceil(refs.length * PAUSE_MS / 1000)} s)` : "") : "";
  }

  async function copy() {
    if (!last) return;
    const text = summaryText(last, location.origin + "/check.html");
    try { await navigator.clipboard.writeText(text); $("#copied").textContent = "Copied."; }
    catch (e) { $("#copied").textContent = "Your browser refused the clipboard; select the list and copy it."; }
    setTimeout(() => { $("#copied").textContent = ""; }, 4000);
  }

  function load(file) {
    if (!file) return;
    if (file.size > 5e6) { $("#status").textContent = "That file is over 5 MB; paste the reference list instead."; return; }
    const reader = new FileReader();                              // read here, in the browser; never uploaded
    reader.onload = () => { $("#refs").value = String(reader.result || ""); showCount(); $("#refs").focus(); };
    reader.readAsText(file);
  }

  document.addEventListener("DOMContentLoaded", () => {
    $("#run").addEventListener("click", run);
    $("#copy").addEventListener("click", copy);
    $("#refs").addEventListener("input", showCount);
    $("#refs").addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) run(); });
    $("#file").addEventListener("change", e => load(e.target.files[0]));
    $("#refs").addEventListener("dragover", e => e.preventDefault());
    $("#refs").addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); load(e.dataTransfer.files[0]); } });
    $("#example").addEventListener("click", e => {
      e.preventDefault();
      $("#refs").value = $("#example-refs").textContent.trim(); showCount(); $("#refs").focus();
    });
    window.__check = { ready: true, extract: t => [...extractDois(t)].sort(), parse: t => parse(t) };
  });
})(typeof window !== "undefined" ? window : globalThis);
