/* Weapon / unit / faction / core keyword tips, datasheet enhancement section, and a glossary audit. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { JSDOM } = require("jsdom");
const { TextEncoder, TextDecoder } = require("node:util");
const C = require(path.join(__dirname, "../app/js/core.js"));
const APP = path.join(__dirname, "..", "app");
const read = (p) => fs.readFileSync(path.join(APP, p), "utf8");
const DS = JSON.parse(read("data/datasheets.json"));
const PTS = JSON.parse(read("data/points.json"));
const GLOSS = DS.weapon_keywords || {};

function legacyWeaponText(k) {
  const base = String(k).replace(/\s+[\dD+\-"]+$/, "").replace(/^\[|\]$/g, "");
  return GLOSS[k] || GLOSS[base] || "";
}

function allWeaponKws() {
  const out = [];
  for (const [fid, f] of Object.entries(DS.factions || {})) {
    for (const [uname, u] of Object.entries(f.units || {})) {
      for (const w of u.wp || []) {
        for (const p of w[2] || []) {
          for (const k of p[7] || []) out.push({ fid, uname, weapon: w[0], k });
        }
      }
    }
  }
  return out;
}

test("keywordText: core weapon abilities, parameters, case, Anti-X, and qualifiers", () => {
  const g = { glossary: GLOSS };
  assert.match(C.keywordText("Lethal Hits", g), /critical hit/i);
  assert.match(C.keywordText("SUSTAINED HITS 2", g), /additional hits/i);
  assert.match(C.keywordText("Anti-Infantry 4+", g), /critical wound/i);
  assert.match(C.keywordText("Twin-Linked", g), /re-roll the wound/i);
  assert.match(C.keywordText("MELTA 2", g), /half range/i);
  assert.match(C.keywordText("BLAST 1", g), /five models/i);
  assert.match(C.keywordText("Devastating wounds", g), /mortal wounds/i);
  const q = C.keywordText("Lethal Hits: non-Monster/Vehicle", g);
  assert.match(q, /critical hit/i);
  assert.match(q, /not a MONSTER or VEHICLE/i);
  assert.match(C.keywordText("Hunter: Monster/Vehicle", g), /only target MONSTER or VEHICLE/i);
});

test("keywordText: faction-specific weapon abilities, including Reverberating Summons", () => {
  const t = C.keywordText("Reverberating Summons", { glossary: GLOSS });
  assert.match(t, /PLAGUEBEARERS/i);
  assert.match(t, /destroyed/i);
  assert.match(C.keywordText("Conversion", { glossary: GLOSS }), /Critical Hit/i);
  assert.match(C.keywordText("Harpooned", { glossary: GLOSS }), /charge/i);
  assert.match(C.keywordText("Hooked", { glossary: GLOSS }), /Fire Overwatch/i);
  const hive = DS.factions.tyranids.units.Sporocyst;
  assert.match(C.keywordText("Hive Defences", { glossary: GLOSS, unitDs: hive }), /Fire Overwatch/i);
});

test("keywordText: category, faction, and unit-name keywords", () => {
  assert.match(C.keywordText("Infantry", { kind: "unit" }), /transports|stratagems/i);
  assert.match(C.keywordText("Battleline", { kind: "unit" }), /Battleline/);
  assert.match(C.keywordText("Death Guard", { kind: "faction" }), /faction keyword/i);
  assert.match(C.keywordText("Great Unclean One", { kind: "unit", unitName: "Great Unclean One" }), /name also counts/i);
  assert.match(C.keywordText("Terminator", { kind: "unit" }), /keyword on this datasheet/i);
  assert.match(C.keywordText("Feel No Pain 5+", { glossary: GLOSS, kind: "core" }), /wound/i);
});

test("audit: weapon, core, unit, and faction keywords have an explanation", () => {
  const wps = allWeaponKws();
  const uniqueW = [...new Set(wps.map((x) => x.k))];
  let weaponBefore = 0, weaponAfter = 0;
  const weaponLeft = [];
  for (const k of uniqueW) {
    if (!legacyWeaponText(k)) weaponBefore++;
    if (!C.keywordText(k, { glossary: GLOSS, kind: "weapon" })) {
      weaponAfter++;
      weaponLeft.push(k);
    }
  }

  let coreBefore = 0, coreAfter = 0;
  const coreLeft = [];
  const uniqueCore = new Set();
  for (const f of Object.values(DS.factions || {})) {
    for (const u of Object.values(f.units || {})) for (const n of u.cr || []) uniqueCore.add(n);
  }
  for (const n of uniqueCore) {
    if (!legacyWeaponText(n)) coreBefore++;
    if (!C.keywordText(n, { glossary: GLOSS, kind: "core", ds: DS })) { coreAfter++; coreLeft.push(n); }
  }

  const idx = C.indexData(PTS);
  let unitBefore = 0, unitAfter = 0, facBefore = 0, facAfter = 0;
  const unitLeft = [], facLeft = [];
  const seenU = new Set(), seenF = new Set();
  for (const f of PTS.factions) {
    const F = idx.factions[f.id];
    for (const u of f.units) {
      for (const k of u.kw || []) {
        const key = k.toLowerCase();
        if (seenU.has(key)) continue; seenU.add(key);
        if (!legacyWeaponText(k)) unitBefore++;
        if (!C.keywordText(k, { glossary: GLOSS, kind: "unit", unitName: u.n, ds: DS, factions: idx.factions })) {
          unitAfter++; unitLeft.push(k);
        }
      }
      const fk = u.fk || f.name;
      const fkKey = String(fk).toLowerCase();
      if (fk && !seenF.has(fkKey)) {
        seenF.add(fkKey);
        if (!legacyWeaponText(fk)) facBefore++;
        if (!C.keywordText(fk, { glossary: GLOSS, kind: "faction", ds: DS, factions: idx.factions })) {
          facAfter++; facLeft.push(fk);
        }
      }
    }
  }

  // persist counts for the report
  const report = {
    weapon: { unique: uniqueW.length, before: weaponBefore, after: weaponAfter, left: weaponLeft },
    core: { unique: uniqueCore.size, before: coreBefore, after: coreAfter, left: coreLeft },
    unit: { unique: seenU.size, before: unitBefore, after: unitAfter, left: unitLeft },
    faction: { unique: seenF.size, before: facBefore, after: facAfter, left: facLeft }
  };
  fs.mkdirSync("/tmp", { recursive: true });
  fs.writeFileSync("/tmp/muster-kw-audit.json", JSON.stringify(report, null, 2));
  console.log("keyword audit", JSON.stringify(report));
  assert.equal(weaponAfter, 0, "unexplained weapon keywords: " + weaponLeft.join(", "));
  assert.equal(coreAfter, 0, "unexplained core abilities: " + coreLeft.join(", "));
  assert.equal(unitAfter, 0, "unexplained unit keywords: " + unitLeft.join(", "));
  assert.equal(facAfter, 0, "unexplained faction keywords: " + facLeft.join(", "));
  assert.ok(weaponBefore > 0, "legacy lookup should have missed some weapon keywords");
});

test("service worker cache is muster-shell-v76", () => {
  assert.match(read("sw.js"), /muster-shell-v76/);
});

const HTML = read("index.html").replace(/<script src="[^"]+"><\/script>/g, "");
const J = (p) => JSON.parse(read(p));
const DATA = { "version.json": J("data/version.json"), "points.json": J("data/points.json"), "datasheets.json": J("data/datasheets.json"), "core_rules.json": J("data/core_rules.json") };
function makeApp(opts) {
  opts = opts || {};
  const dom = new JSDOM(HTML, { url: "http://localhost:8765/" + (opts.hash || ""), runScripts: "dangerously", pretendToBeVisual: true,
    beforeParse(w) {
      for (const [k, v] of Object.entries(opts.storage || {})) w.localStorage.setItem(k, v);
      const dev = { phone: !!opts.phone, touch: !!(opts.phone || opts.tablet) };
      const mq = (q) => /max-width/.test(q) ? dev.phone : /hover: hover/.test(q) ? !dev.touch : /hover: none|pointer: coarse/.test(q) ? dev.touch : false;
      w.matchMedia = (q) => ({ get matches() { return mq(q); }, media: q, addEventListener() {}, removeEventListener() {} });
      w.TextEncoder = TextEncoder; w.TextDecoder = TextDecoder; w.scrollTo = () => {};
      w.fetch = async (url) => { const k = Object.keys(DATA).find((x) => String(url).split("?")[0].endsWith(x)); return k ? { ok: true, status: 200, json: async () => JSON.parse(JSON.stringify(DATA[k])) } : { ok: false, status: 404, json: async () => ({}) }; };
    } });
  const w = dom.window;
  w.eval(read("js/config.js")); w.MUSTER_CONFIG = { SUPABASE_URL: "", SUPABASE_ANON_KEY: "" };
  for (const f of ["core", "sync", "stats", "app"]) w.eval(read(`js/${f}.js`));
  return { w, d: w.document };
}
const tick = (ms) => new Promise((r) => setTimeout(r, ms || 0));
async function until(fn, ms) { const t0 = Date.now(); while (Date.now() - t0 < (ms || 4000)) { const v = fn(); if (v) return v; await tick(10); } throw new Error("timeout"); }
const click = (w, el) => { assert.ok(el, "element exists"); el.dispatchEvent(new w.MouseEvent("click", { bubbles: true, cancelable: true })); };
const go = async (w, hash) => { w.location.hash = hash; await tick(5); w.Muster.route(); };

function findKw(root, name) {
  return [...root.querySelectorAll("[data-testid=kw]")].find((el) => el.textContent === name);
}

test("tapping Reverberating Summons shows its rule and does not toggle surrounding details", async () => {
  const { w, d } = makeApp({ phone: true });
  await until(() => d.querySelector(".lists-page"));
  const F = w.Muster.S.idx.factions["death-guard"];
  const u = F.units["Great Unclean One"];
  const host = d.createElement("details");
  host.className = "coll profiles";
  host.open = true;
  host.innerHTML = `<summary>Profiles</summary><div class="cb">${w.Muster.datasheetHtml(F, u)}</div>`;
  d.body.appendChild(host);
  const btn = findKw(host, "Reverberating Summons");
  assert.ok(btn, "Reverberating Summons is a tappable keyword on the Doomsday bell");
  const tip = btn.nextElementSibling;
  assert.ok(tip && tip.classList.contains("kw-tip"));
  assert.equal(tip.hidden, true);
  click(w, btn);
  assert.equal(host.open, true, "tapping the keyword does not toggle <details>");
  assert.equal(tip.hidden, false);
  assert.match(tip.textContent, /PLAGUEBEARERS/i);
  assert.equal(btn.getAttribute("aria-expanded"), "true");
  click(w, btn);
  assert.equal(tip.hidden, true, "tapping again closes the tip");
  click(w, btn);
  assert.equal(tip.hidden, false);
  click(w, host.querySelector("[data-testid=datasheet]") || host);
  assert.equal(tip.hidden, true, "tapping elsewhere closes the tip");
  assert.equal(host.open, true);
  const lethal = findKw(host, "Lethal Hits");
  assert.ok(lethal);
  click(w, lethal);
  assert.match(lethal.nextElementSibling.textContent, /critical hit/i);
  assert.equal(host.open, true);
});

test("tapping a unit keyword in the Keywords section shows an explanation", async () => {
  const { w, d } = makeApp({ phone: true });
  await until(() => d.querySelector(".lists-page"));
  const F = w.Muster.S.idx.factions["death-guard"];
  const u = F.units["Lord of Virulence"];
  const host = d.createElement("div");
  host.innerHTML = w.Muster.datasheetHtml(F, u);
  d.body.appendChild(host);
  const sec = host.querySelector("[data-testid=ds-keywords]");
  assert.ok(sec);
  const btn = findKw(sec, "Infantry");
  assert.ok(btn, "Infantry is tappable in the Keywords section");
  const tip = btn.nextElementSibling;
  assert.equal(tip.hidden, true);
  click(w, btn);
  assert.equal(tip.hidden, false);
  assert.match(tip.textContent, /Infantry|transports|foot troops/i);
  const fac = findKw(sec, "Death Guard");
  assert.ok(fac, "Death Guard faction keyword is tappable");
  click(w, fac);
  assert.equal(tip.hidden, true, "opening another keyword closes the first");
  assert.match(fac.nextElementSibling.textContent, /faction keyword/i);
});

test("assigned enhancement appears on the unit datasheet with name, points and rules", async () => {
  const { w, d } = makeApp({ phone: true });
  await until(() => d.querySelector(".lists-page"));
  const C0 = w.MusterCore, S = w.Muster.S, F = S.idx.factions["death-guard"];
  const l = C0.newList({ name: "DG enh", faction: "death-guard", sub: "death-guard", size: "strikeforce" });
  l.dets = ["Virulent Vectorium"];
  const e = C0.newEntry(F.units["Lord of Virulence"]);
  e.enh = { det: "Virulent Vectorium", name: "Arch Contaminator" };
  l.entries.push(e); S.lists.push(l);
  const c = C0.calcList(l, S.idx);
  const r = c.entries[0];
  const html = w.Muster.memberDatasheet(F, r);
  const host = d.createElement("div");
  host.innerHTML = html;
  const sec = host.querySelector("[data-testid=ds-enh]");
  assert.ok(sec, "Enhancement section is on the datasheet");
  assert.match(sec.querySelector(".ds-h").textContent, /^Enhancement$/i);
  assert.match(sec.textContent, /Arch Contaminator/);
  assert.match(sec.textContent, /25 pts/);
  assert.match(sec.textContent, /re-roll the Wound roll/i);
  assert.match(sec.textContent, /Virulent Vectorium/);

  // also in the editor unit panel (Profiles) and Play datasheet
  await go(w, "#/list/" + l.id);
  await until(() => d.querySelector(".editor"));
  click(w, d.querySelector(`[data-testid=select-entry][data-uid="${e.uid}"], [data-action=select-entry][data-uid="${e.uid}"], .urow[data-uid="${e.uid}"]`) || d.querySelector(".urow"));
  const profiles = await until(() => d.querySelector("[data-testid=profiles] [data-testid=ds-enh], [data-testid=ds-enh]"));
  assert.match(profiles.textContent, /Arch Contaminator/);
  assert.match(profiles.textContent, /25 pts/);
});
