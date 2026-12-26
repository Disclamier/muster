/* Titanic Support: Show Titans toggle, faction eligibility, 1-Titan cap, points and datasheets */
const test = require("node:test"), assert = require("node:assert");
const fs = require("node:fs"), path = require("node:path");
const C = require("../app/js/core.js"), P = require("../app/data/points.json");
const DS = JSON.parse(fs.readFileSync(path.join(__dirname, "../app/data/datasheets.json"), "utf8"));
const I = C.indexData(P);
C.setUnitAbilities(DS);

const IMPERIUM = ["adepta-sororitas", "adeptus-custodes", "adeptus-mechanicus", "astra-militarum", "black-templars",
  "blood-angels", "dark-angels", "deathwatch", "grey-knights", "imperial-agents", "imperial-knights", "space-marines", "space-wolves"];
const CHAOS = ["chaos-space-marines", "death-guard", "emperors-children", "thousand-sons", "world-eaters", "chaos-daemons", "chaos-knights"];
const NO_TITANS = ["aeldari", "drukhari", "genestealer-cults", "leagues-of-votann", "necrons", "orks", "tau-empire", "tyranids",
  "titan-legions", "chaos-titan-legions"];
const LOYAL = [["Warhound Titan", 1100], ["Reaver Titan", 2200], ["Warbringer Nemesis Titan", 2600], ["Warlord Titan", 3500]];
const TRAITOR = [["Chaos Warhound Titan", 1100], ["Chaos Reaver Titan", 2200], ["Chaos Warbringer Nemesis Titan", 2600], ["Chaos Warlord Titan", 3500]];

function list(fid, spec, dets) {
  const F = I.factions[fid];
  const l = C.newList({ name: "t", faction: fid, sub: fid, size: "onslaught" });
  l.dets = dets || (Object.keys(F.dets)[0] ? [Object.keys(F.dets)[0]] : []);
  for (const n of spec) l.entries.push(C.newEntry(F.units[n]));
  if (l.entries[0]) l.entries[0].warlord = true;
  return { l, c: C.calcList(l, I), F };
}
const errs = (c, rx) => c.errors.map((e) => e.msg).filter((m) => rx.test(m));

test("Titanic Support allies exist only on Imperium and Chaos factions that can take Titans", () => {
  const loyalNames = LOYAL.map(([n]) => n).sort();
  const traitorNames = TRAITOR.map(([n]) => n).sort();
  for (const fid of IMPERIUM) {
    const F = I.factions[fid];
    assert.ok(C.factionHasTitans(F), fid);
    assert.deepEqual(Object.values(F.units).filter((u) => u.tn).map((u) => u.n).sort(), loyalNames, fid + " gets only Imperial Titans");
    for (const [n, pts] of LOYAL) {
      const u = F.units[n];
      assert.ok(u && u.tn && u.ally && u.ally.label === "Titanic Support", `${fid} ${n}`);
      assert.equal(C.minCost(u, 1), pts, `${fid} ${n} points`);
      assert.ok((u.kw || []).some((k) => /imperium/i.test(k)), `${fid} ${n} Imperium`);
      assert.ok(DS.factions[fid].units[n] && DS.factions[fid].units[n].s && DS.factions[fid].units[n].s.W, `${fid} ${n} datasheet`);
    }
    for (const [n] of TRAITOR) assert.ok(!F.units[n], `${fid} has no ${n}`);
  }
  for (const fid of CHAOS) {
    const F = I.factions[fid];
    assert.ok(C.factionHasTitans(F), fid);
    assert.deepEqual(Object.values(F.units).filter((u) => u.tn).map((u) => u.n).sort(), traitorNames, fid + " gets only Chaos Titans");
    for (const [n, pts] of TRAITOR) {
      const u = F.units[n];
      assert.ok(u && u.tn && u.ally && u.ally.label === "Titanic Support", `${fid} ${n}`);
      assert.equal(C.minCost(u, 1), pts, `${fid} ${n} points`);
      assert.ok((u.kw || []).some((k) => /chaos/i.test(k)), `${fid} ${n} Chaos`);
      assert.ok(!(u.kw || []).some((k) => /imperium/i.test(k)), `${fid} ${n} not Imperium`);
      assert.ok(DS.factions[fid].units[n] && DS.factions[fid].units[n].s && DS.factions[fid].units[n].s.W, `${fid} ${n} datasheet`);
    }
    for (const [n] of LOYAL) assert.ok(!F.units[n], `${fid} has no ${n}`);
  }
  for (const fid of NO_TITANS) {
    assert.ok(!C.factionHasTitans(I.factions[fid]), fid);
    assert.ok(!Object.values(I.factions[fid].units).some((u) => u.tn), fid + " no Titanic Support copies");
    for (const [n] of LOYAL.concat(TRAITOR)) {
      if ((fid === "titan-legions" && LOYAL.some(([x]) => x === n)) || (fid === "chaos-titan-legions" && TRAITOR.some(([x]) => x === n))) continue;
      assert.ok(!I.factions[fid].units[n], `${fid} must not field ${n}`);
    }
  }
});

test("native Titan Legions keep their own Titans; Aeldari keep Phantom and Revenant", () => {
  for (const [n, pts] of LOYAL) {
    const u = I.factions["titan-legions"].units[n];
    assert.ok(u && !u.tn && !u.af, n);
    assert.equal(C.minCost(u, 1), pts);
  }
  for (const [n, pts] of TRAITOR) {
    const u = I.factions["chaos-titan-legions"].units[n];
    assert.ok(u && !u.tn && !u.af, n);
    assert.equal(C.minCost(u, 1), pts);
    assert.ok((u.kw || []).some((k) => /chaos/i.test(k)), n);
  }
  assert.equal(C.minCost(I.factions.aeldari.units["Phantom Titan"], 1), 2100);
  assert.equal(C.minCost(I.factions.aeldari.units["Revenant Titan"], 1), 1100);
  assert.ok(!I.factions.aeldari.units["Warhound Titan"]);
});

test("Titanic Support: one Titan per army; Chaos Warbringer buffs Chaos models", () => {
  const one = list("space-marines", ["Intercessor Squad", "Warhound Titan"]);
  assert.deepEqual(errs(one.c, /Titanic Support/), []);
  const two = list("space-marines", ["Intercessor Squad", "Warhound Titan", "Reaver Titan"]);
  assert.equal(errs(two.c, /Titanic Support: 2 \/ 1 Titan/).length, 1);
  const chaos = list("world-eaters", ["Khorne Berzerkers", "Chaos Warhound Titan"]);
  assert.deepEqual(errs(chaos.c, /Titanic Support/), []);
  const fire = (DS.factions["chaos-titan-legions"].units["Chaos Warbringer Nemesis Titan"].ab || []).find((a) => a[0] === "Titanic Fire Support");
  assert.match(fire[1], /friendly Chaos model/);
  assert.doesNotMatch(fire[1], /friendly Imperium model/);
});

test("new lists default Show Titans off", () => {
  assert.equal(C.newList({ faction: "space-marines" }).showTitans, false);
  assert.equal(C.newList({ faction: "necrons" }).showTitans, false);
});
