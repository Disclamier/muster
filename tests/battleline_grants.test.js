const test = require("node:test"), assert = require("node:assert");
const C = require("../app/js/core.js"), P = require("../app/data/points.json");
const I = C.indexData(P);
// Detachment rules that give units BATTLELINE (e.g. Shamblerot Vectorium: POXWALKERS units gain BATTLELINE) raise the
// per-datasheet unit limit from 3 to 6 (Strike Force), data-driven from each detachment's rule text.
const limErrs = (l) => C.calcList(l, I).errors.map((e) => e.msg).filter((m) => /: \d+ \/ \d+ units$/.test(m));
const mk = (fid, dets, unit, n, wl) => ({ id: "t", name: "t", faction: fid, sub: fid, size: "strikeforce", dets,
  entries: [...(wl ? [{ uid: "w", unit: wl, models: 1, wargear: {}, addons: [], enh: null, warlord: true }] : []),
    ...Array.from({ length: n }, (_, i) => ({ uid: "u" + i, unit, models: 1, wargear: {}, addons: [], enh: null, warlord: false }))] });

test("Shamblerot Vectorium: Poxwalkers 6 ok, 7 over (7 / 6); other detachments keep 3", () => {
  const sv = ["Shamblerot Vectorium"];
  assert.deepEqual(limErrs(mk("death-guard", sv, "Poxwalkers", 6)), []);
  assert.deepEqual(limErrs(mk("death-guard", sv, "Poxwalkers", 7)), ["Poxwalkers: 7 / 6 units"]);
  assert.deepEqual(limErrs(mk("death-guard", ["Virulent Vectorium"], "Poxwalkers", 4)), ["Poxwalkers: 4 / 3 units"]);
  assert.deepEqual(limErrs(mk("death-guard", sv, "Blightlord Terminators", 4)), ["Blightlord Terminators: 4 / 3 units"]);   // only the named datasheet
});
test("unitLimit takes the grant predicate", () => {
  const F = I.factions["death-guard"], u = F.units["Poxwalkers"], size = I.sizes.strikeforce;
  assert.equal(C.unitLimit(u, size), 3);
  assert.equal(C.unitLimit(u, size, C.battlelineGrants({ dets: ["Shamblerot Vectorium"], entries: [] }, F)), 6);
  assert.equal(C.battlelineGrants({ dets: ["Virulent Vectorium"], entries: [] }, F), null);
});
test("every detachment that grants BATTLELINE raises its units to 6 and only while that detachment is selected", () => {
  let found = 0;
  for (const [fid, F] of Object.entries(I.factions)) for (const [dn, d] of Object.entries(F.dets)) {
    const rules = C.detBattlelineRules(d); if (!rules.length) continue;
    for (const r of rules) {
      let wl = null, g;
      if (r.wl) {   // conditional on the Warlord: find a datasheet that satisfies it
        for (const w of Object.values(F.units)) { const gg = C.battlelineGrants({ dets: [dn], entries: [{ unit: w.n, warlord: true }] }, F); if (gg) { wl = w.n; g = gg; break; } }
        assert.ok(wl, `${dn}: no Warlord datasheet satisfies ${JSON.stringify(r.wl)}`);
      } else g = C.battlelineGrants({ dets: [dn], entries: [] }, F);
      const targets = Object.values(F.units).filter((u) => g(u) && !C.isBattleline(u) && !C.isEpicHero(u));
      assert.ok(targets.length, `${dn} grants nothing`); found++;
      for (const u of targets) {
        assert.deepEqual(limErrs(mk(fid, [dn], u.n, 6, wl)), [], `${dn}: ${u.n} x6`);
        assert.deepEqual(limErrs(mk(fid, [dn], u.n, 7, wl)), [`${u.n}: 7 / 6 units`], `${dn}: ${u.n} x7`);
        const other = Object.keys(F.dets).find((x) => x !== dn && !C.detBattlelineRules(F.dets[x]).some((q) => C.battlelineGrants({ dets: [x], entries: wl ? [{ unit: wl, warlord: true }] : [] }, F) && C.battlelineGrants({ dets: [x], entries: wl ? [{ unit: wl, warlord: true }] : [] }, F)(u)));
        assert.deepEqual(limErrs(mk(fid, [other], u.n, 4, wl)), [`${u.n}: 4 / 3 units`], `${other}: ${u.n} x4 without grant`);
      }
    }
  }
  assert.ok(found >= 20, "expected the 20 known grants, found " + found);
});
test("Bridgehead Strike (Astra Militarum): Tempestus Scions are Battleline only with a Tempestus Officer Warlord", () => {
  const F = I.factions["astra-militarum"], u = F.units["Tempestus Scions"];
  assert.equal(C.battlelineGrants({ dets: ["Bridgehead Strike"], entries: [] }, F), null);
  assert.equal(C.battlelineGrants({ dets: ["Bridgehead Strike"], entries: [{ unit: "Cadian Command Squad", warlord: true }] }, F), null);
  assert.equal(C.battlelineGrants({ dets: ["Bridgehead Strike"], entries: [{ unit: "Militarum Tempestus Command Squad", warlord: true }] }, F)(u), true);
});
