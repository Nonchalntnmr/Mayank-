// Matching references that carry no DOI (TITLES_PROTOCOL.md). It runs check.html's own code (scripts/mayank_site/check.js).
//   node titles.cjs dev       draw a development set (random papers NOT in sample.json), format them, run the matcher;
//                             the rules were tuned on this set only (titles-dev.json)
//   node titles.cjs sample    format the 200 papers of sample.json as references without DOIs (titles-sample.json),
//                             frozen and committed before `measure` runs
//   node titles.cjs measure   run the matcher on titles-sample.json against the live Crossref, once (titles-results.json)
//   node titles.cjs measure --after-fix   the same, not blind, after the fix for the blind run's miss
// Crossref's public pool: one request a second, one at a time. Needs node 18+ (fetch).
"use strict";
const fs = require("fs"), path = require("path");
const C = require(path.join(__dirname, "..", "..", "scripts", "mayank_site", "check.js"));
const HERE = __dirname, API = "https://api.crossref.org/works";
const sleep = ms => new Promise(r => setTimeout(r, ms));
const OPTS = { headers: { Accept: "application/json" } };
let lastAt = 0;
async function paced(fn) { const w = lastAt + 1100 - Date.now(); if (w > 0) await sleep(w); lastAt = Date.now(); return fn(); }
const f = (url, o) => paced(() => fetch(url, o));
async function json(url) {
  for (let i = 0; i < 4; i++) {
    const r = await f(url, OPTS);
    if (r.ok) return r.json();
    if (r.status === 404) return null;
    await sleep(5000 * (i + 1));
  }
  throw new Error("Crossref kept failing: " + url);
}

const clean = s => String(s || "").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();
function initials(given) { return clean(given).split(/[\s-]+/).filter(Boolean).map(g => g[0].toUpperCase() + ".").join(" "); }

// Two common styles, alternating: IEEE (quoted title) and APA (year after the authors). No DOI, no link.
function format(m, i) {
  const title = clean((m.title || [""])[0]).replace(C.RENAMED, "");   // cited by its original title
  const authors = (m.author || []).filter(a => a.family || a.name).slice(0, 6);
  const journal = clean((m["short-container-title"] || [])[0] || (m["container-title"] || [])[0] || "");
  const y = ((m.issued || {})["date-parts"] || [[]])[0][0] || "";
  const vol = m.volume || "", iss = m.issue || "", pages = m.page || "";
  if (i % 2 === 0) {
    const names = authors.map(a => a.family ? `${initials(a.given)} ${clean(a.family)}`.trim() : clean(a.name));
    const who = names.length > 3 ? names[0] + " et al." : names.length > 1 ? names.slice(0, -1).join(", ") + ", and " + names.at(-1) : names[0] || "";
    return `[${i + 1}] ${who}, "${title}," ${journal}${vol ? `, vol. ${vol}` : ""}${iss ? `, no. ${iss}` : ""}${pages ? `, pp. ${pages}` : ""}${y ? `, ${y}` : ""}.`;
  }
  const names = authors.map(a => a.family ? `${clean(a.family)}, ${initials(a.given)}`.replace(/, $/, "") : clean(a.name));
  const who = names.length > 1 ? names.slice(0, -1).join(", ") + ", & " + names.at(-1) : names[0] || "";
  return `${who} (${y}). ${title}. ${journal}${vol ? `, ${vol}` : ""}${iss ? `(${iss})` : ""}${pages ? `, ${pages}` : ""}.`;
}

async function meta(doi) { const j = await json(`${API}/${encodeURIComponent(doi)}`); return j && j.message; }

async function runSet(set) {
  const out = [];
  for (const [k, x] of set.entries()) {
    const items = ((await json(C.searchUrl(x.ref))).message || {}).items || [];   // what lookupRef asks, on the page
    const item = C.matchRef(x.ref, items);
    const v = item ? C.verdict(item) : null;
    out.push({ ...x, accepted: item ? C.normalize(item.DOI) : null, status: v ? v.status : (item ? "clean" : null),
      candidates: items.map(c => ({ doi: C.normalize(c.DOI), title: clean((c.title || [""])[0]).slice(0, 120), refused: C.refuse(x.ref, c) })) });
    process.stderr.write(`\r${k + 1}/${set.length}`);
  }
  process.stderr.write("\n");
  return out;
}

function score(rows) {
  const ret = rows.filter(r => r.group === "retracted"), con = rows.filter(r => r.group === "control");
  const s = {
    retracted_alerted: ret.filter(r => r.accepted === r.doi && r.status === "retracted").length + "/" + ret.length,
    controls_alerted_retracted: con.filter(r => r.status === "retracted").length + "/" + con.length,
    wrong_doi_accepted: rows.filter(r => r.accepted && r.accepted !== r.doi).length + "/" + rows.length,
    matched: rows.filter(r => r.accepted === r.doi).length + "/" + rows.length,
    unmatched: rows.filter(r => !r.accepted).length + "/" + rows.length,
  };
  return s;
}

async function build(groups) {
  const set = [];
  let i = 0;
  for (const [group, dois] of groups) for (const doi of dois) {
    const m = await meta(doi);
    if (!m) { set.push({ group, doi, ref: null, note: "no Crossref record" }); continue; }
    set.push({ group, doi, ref: format(m, i++) });
    process.stderr.write(`\r${set.length}`);
  }
  process.stderr.write("\n");
  return set;
}

(async () => {
  const cmd = process.argv[2];
  if (cmd === "dev") {
    const frozen = JSON.parse(fs.readFileSync(path.join(HERE, "sample.json")));
    const avoid = new Set([...frozen.retracted, ...frozen.controls].map(C.normalize));
    const ctl = ((await json(`${API}?sample=40&filter=type:journal-article&select=DOI`)).message.items).map(x => C.normalize(x.DOI));
    const notes = (await json(`${API}?sample=40&filter=update-type:retraction&select=DOI,update-to`)).message.items;
    const ret = [...new Set(notes.flatMap(n => (n["update-to"] || []).filter(u => u.type === "retraction").map(u => C.normalize(u.DOI))))];
    const set = await build([["retracted", ret.filter(d => !avoid.has(d)).slice(0, 30)], ["control", ctl.filter(d => !avoid.has(d)).slice(0, 30)]]);
    const rows = await runSet(set.filter(x => x.ref));
    fs.writeFileSync(path.join(HERE, "titles-dev.json"), JSON.stringify({ drawn: new Date().toISOString(), score: score(rows), rows }, null, 1) + "\n");
    console.log(JSON.stringify(score(rows)));
  } else if (cmd === "sample") {
    const frozen = JSON.parse(fs.readFileSync(path.join(HERE, "sample.json")));
    const set = await build([["retracted", frozen.retracted.map(C.normalize)], ["control", frozen.controls.map(C.normalize)]]);
    fs.writeFileSync(path.join(HERE, "titles-sample.json"), JSON.stringify({ made: new Date().toISOString(), from: "sample.json", set }, null, 1) + "\n");
    console.log(set.length, "references;", set.filter(x => !x.ref).length, "without a Crossref record");
  } else if (cmd === "measure") {
    const { set } = JSON.parse(fs.readFileSync(path.join(HERE, "titles-sample.json")));
    const t0 = Date.now(), rows = await runSet(set.filter(x => x.ref));
    const s = score(rows), name = process.argv[3] === "--after-fix" ? "titles-results-after-fix.json" : "titles-results.json";
    fs.writeFileSync(path.join(HERE, name), JSON.stringify({ measured: new Date().toISOString(), seconds: Math.round((Date.now() - t0) / 1000), score: s, rows }, null, 1) + "\n");
    console.log(JSON.stringify(s));
  } else {
    console.error("usage: node titles.cjs dev | sample | measure"); process.exit(2);
  }
})().catch(e => { console.error(e); process.exit(1); });
