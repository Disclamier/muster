const test = require("node:test"), assert = require("node:assert");
const C = require("../app/js/core.js"), P = require("../app/data/points.json"), D = require("../app/data/datasheets.json");
const CUR = require("../scraper/overrides/curated_datasheets.json");
const I = C.indexData(P);
const ds = (f, n) => D.factions[f].units[n];
const unit = (f, n) => P.factions.find((x) => x.id === f).units.find((u) => u.n === n);

test("every curated datasheet and two-source fix is in the published data (the daily build applies the same file)", () => {
  for (const [fid, us] of Object.entries(CUR.factions)) for (const [n, rec] of Object.entries(us)) {
    const d = ds(fid, n); assert.ok(d, `${fid}|${n}`); assert.deepEqual(d.s, rec.s, `${fid}|${n}`);
    assert.ok(unit(fid, n).kw.length, `${fid}|${n} keywords`);
  }
  for (const [scope, us] of Object.entries(CUR.fixes)) {
    if (scope === "note") continue;
    const fids = scope === "*" ? Object.keys(D.factions) : [scope];
    for (const [n, p] of Object.entries(us)) for (const fid of fids) {
      const d = D.factions[fid] && D.factions[fid].units[n]; if (!d) { if (scope !== "*") assert.fail(`${fid}|${n} missing`); continue; }
      if (p.s) for (const [k, v] of Object.entries(p.s)) assert.equal(d.s[k], v, `${fid}|${n} ${k}`);
      if (p.sx) assert.deepEqual(d.sx, p.sx);
      if (p.replace) assert.deepEqual(d.wp, p.replace.wp);
      if (p.lo) assert.deepEqual(unit(fid, n).lo, p.lo);
      if (p.ml) assert.deepEqual(d.ml, p.ml, `${fid}|${n} ml`);
      if (p.comp) assert.deepEqual(d.comp, p.comp, `${fid}|${n} comp`);
      if (p.wp) for (const [wn, spec] of Object.entries(p.wp)) {
        const w = d.wp.find((x) => C.norm(x[0]) === C.norm(spec.n || wn) || C.norm(x[0]) === C.norm(wn));
        assert.ok(w, `${fid}|${n} ${wn}`);
        if (spec.n) assert.equal(w[0], spec.n, `${fid}|${n} ${wn} renamed`);
        if (spec.set) assert.deepEqual(w[2], spec.set, `${fid}|${n} ${wn} set`);
        for (const [pn, pe] of Object.entries(spec.prof || {})) {
          const profs = w[2].filter((pr) => pn === "*" || C.norm(pr[0]) === C.norm(pn) || (pn === "" && pr[0] == null));
          assert.ok(profs.length, `${fid}|${n} ${wn} ${pn}`);
          for (const pr of profs) {
            if (pe.r != null) assert.equal(pr[1], pe.r);
            if (pe.a != null) assert.equal(pr[2], pe.a);
            if (pe.bs != null) assert.equal(pr[3], pe.bs);
            if (pe.s != null) assert.equal(pr[4], pe.s);
            if (pe.ap != null) assert.equal(pr[5], pe.ap);
            if (pe.d != null) assert.equal(pr[6], pe.d);
            if (pe.kw) assert.deepEqual(pr[7], pe.kw);
          }
        }
      }
      for (const a of p.wa_add || []) assert.ok(d.wa.some((x) => x[0] === a[0]), `${fid}|${n} ${a[0]}`);
    }
  }
});

test("New Recruit parity fixes: Pink Horrors stat line, Wolf Scouts profiles, Death Company Dreadnought M10\", Deathwatch Kill Team T5, Krieg vox-caster, Legends Venerable Dreadnought options", () => {
  assert.deepEqual([ds("chaos-daemons", "Pink Horrors").s.LD, ds("chaos-daemons", "Pink Horrors").s.OC], ["7+", "2"]);
  assert.equal(ds("space-wolves", "Wolf Scouts").s.SV, "3+"); assert.equal(ds("space-wolves", "Wolf Scouts").sx[0][0], "Hunting Wolf");
  assert.equal(ds("blood-angels", "Death Company Dreadnought").s.M, '10"');
  for (const [f, F] of Object.entries(D.factions)) if (F.units["Deathwatch Kill Team"]) assert.equal(F.units["Deathwatch Kill Team"].s.T, "5", f);
  assert.ok(ds("astra-militarum", "Death Korps of Krieg").wa.some((a) => a[0] === "Vox-caster"));
  // Legends Venerable Dreadnought: generic loadout (twin lascannon / missile launcher ...) and it prices + calculates
  const l = { id: "v", faction: "space-wolves", sub: "space-wolves", size: "strikeforce", dets: [], showLegends: true,
    entries: [{ uid: "a", unit: "Venerable Dreadnought [Legends]", models: 1, wargear: {}, addons: [], enh: null, lo: { c: { "Venerable Dreadnought": 1 }, p: { "Venerable Dreadnought|Assault cannon": { "Twin lascannon": 1 }, "Venerable Dreadnought|Dreadnought fist and storm bolter": { "Missile launcher": 1 } } } }] };
  const c = C.calcList(l, I); assert.equal(c.total, 165);
  assert.match(JSON.stringify(c.entries[0].loLines || []), /Twin lascannon/);
});
