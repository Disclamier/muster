/* Necron fixes (v59): Canoptek Macrocytes loadout (GW app = Wahapedia), Tomb Blades wargear abilities in the stats view */
const test = require("node:test"), assert = require("node:assert");
const C = require("../app/js/core.js"), P = require("../app/data/points.json"), D = require("../app/data/datasheets.json");
const I = C.indexData(P); C.setUnitAbilities(D);
const NF = P.factions.find((f) => f.id === "necrons"), U = (n) => NF.units.find((u) => u.n === n), DS = (n) => D.factions.necrons.units[n];

test("Macrocytes: default 5 x gauss scalpel + claws; all may take tesla casters; 1 atomiser beam + nanoscarab projector; 1 accelerator mandible", () => {
  const u = U("Canoptek Macrocytes");
  let lo = C.getLoadout(u, {}, 5);
  assert.deepEqual(C.loadoutLines(u, lo).map(C.loadoutText), ["5x Canoptek Macrocyte: Claws, Gauss scalpel"]);
  lo = C.getLoadout(u, { lo: { c: lo.c, p: { "Canoptek Macrocyte|Ranged weapon": { "Tesla caster": 5 } } } }, 5);
  assert.deepEqual(C.loadoutIssues(u, lo, 5), []); assert.equal(lo.p["Canoptek Macrocyte|Ranged weapon"]["Tesla caster"], 5);
  lo = C.setModelCount(u, lo, "Canoptek Macrocyte w/ atomiser beam", 1, 5);
  lo = C.setModelCount(u, lo, "Canoptek Macrocyte w/ accelerator mandible", 1, 5);
  lo = C.getLoadout(u, { lo }, 5);
  assert.deepEqual(lo.c, { "Canoptek Macrocyte": 3, "Canoptek Macrocyte w/ atomiser beam": 1, "Canoptek Macrocyte w/ accelerator mandible": 1 });
  assert.deepEqual(C.loadoutIssues(u, lo, 5), []);
  assert.deepEqual(C.loadoutLines(u, lo).map(C.loadoutText), ["3x Canoptek Macrocyte: Claws, Tesla caster", "1x Canoptek Macrocyte w/ atomiser beam: Claws, Atomiser beam, Nanoscarab projector", "1x Canoptek Macrocyte w/ accelerator mandible: Claws, Accelerator mandible"]);
  // no second atomiser / mandible
  assert.equal(C.setModelCount(u, lo, "Canoptek Macrocyte w/ atomiser beam", 2, 5).c["Canoptek Macrocyte w/ atomiser beam"], 1);
  // every weapon profile exists for the stats view
  const wp = DS(u.n).wp.map((w) => w[0]);
  for (const g of ["Gauss scalpel", "Tesla caster", "Atomiser beam", "Claws"]) assert.ok(wp.includes(g), g);
  assert.deepEqual(C.wargearAbilities(u, DS(u.n)).map((a) => a[1]), ["Nanoscarab Projector", "Accelerator Mandible"]);
});

test("Tomb Blades: Shieldvanes / Nebuloscope / Shadowloom are wargear abilities; one of nebuloscope/shadowloom per model", () => {
  const u = U("Tomb Blades"), ds = DS("Tomb Blades");
  assert.deepEqual(C.wargearAbilities(u, ds).map((a) => a[1]).sort(), ["Nebuloscope", "Shadowloom", "Shieldvanes"]);
  const s = C.loModel(u).types[0].slots.map((x) => x.name);
  assert.deepEqual(s, ["Weapon", "Shieldvanes", "Nebuloscope or Shadowloom"]);
  const lo = C.getLoadout(u, { lo: { c: { "Tomb Blade": 3 }, p: { "Tomb Blade|Nebuloscope or Shadowloom": { Nebuloscope: 2, Shadowloom: 2 } } } }, 3);
  assert.ok(Object.values(lo.p["Tomb Blade|Nebuloscope or Shadowloom"]).reduce((a, b) => a + b, 0) <= 3);
});

test("Shieldvanes change Sv/M: unconditional on all bearers, conditional (naming the bearers) on some", () => {
  const u = U("Tomb Blades"), wp = DS(u.n).wp.map((w) => w[0]), F = I.factions.necrons;
  const lo = (n) => ({ c: { "Tomb Blade": 3 }, p: { "Tomb Blade|Weapon": { "Twin gauss blaster": 3 }, "Tomb Blade|Shieldvanes": { Shieldvanes: n } } });
  let m = C.entryStatMods(F, { unit: u, lo: lo(3), entry: {} }, [], wp);
  assert.equal(C.statWithMods("SV", "4+", m).v, "3+"); assert.equal(C.statWithMods("M", '12"', m).v, '8"'); assert.equal(C.statWithMods("SV", "4+", m).cond, false);
  m = C.entryStatMods(F, { unit: u, lo: lo(1), entry: {} }, [], wp);
  const x = C.statWithMods("SV", "4+", m); assert.equal(x.v, "3+"); assert.equal(x.cond, true); assert.match(m[0].cond, /1 of 3 models with Shieldvanes/);
  assert.deepEqual(C.entryStatMods(F, { unit: u, lo: lo(0), entry: {} }, [], wp), []);
  assert.deepEqual(C.enhStatMods("The bearer has a 3+ Save characteristic and a Move characteristic of 8\".", {}).map((z) => [z.stat, z.v]), [["M", '8"'], ["SV", "3+"]]);
});

test("eye view items: T'au drones map to their weapon profiles", () => {
  assert.deepEqual(C.gearWeapons("Gun Drone", ["Pulse rifle", "Twin pulse carbine"]), [["Twin pulse carbine", 1]]);
  assert.deepEqual(C.gearWeapons("Missile Drone", ["Missile pod", "Burst cannon"]), [["Missile pod", 1]]);
});

/* "Any number of models can each be equipped with one of the following: 1 particle caster; 1 transdimensional beamer."
   Each model takes one or neither. The two guns share that budget, so a unit cannot take more than its model count in total. */
function wraithPicks(n, picks) {
  const u = U("Canoptek Wraiths");
  const lo = C.getLoadout(u, { lo: { c: { "Wraith w/ claws": n }, p: { "Wraith w/ claws|Wargear Options": picks } } }, n);
  return lo.p["Wraith w/ claws|Wargear Options"];
}
test("Canoptek Wraiths: each model may take 1 particle caster or 1 transdimensional beamer, total capped at the model count", () => {
  const u = U("Canoptek Wraiths");
  for (const n of [3, 6]) {
    const none = C.getLoadout(u, null, n);
    assert.deepEqual(none.p["Wraith w/ claws|Wargear Options"], {});
    assert.deepEqual(C.loadoutIssues(u, none, n), []);
    const allCaster = wraithPicks(n, { "Particle caster": n });
    assert.equal(allCaster["Particle caster"], n);
    assert.deepEqual(C.loadoutIssues(u, C.getLoadout(u, { lo: { c: { "Wraith w/ claws": n }, p: { "Wraith w/ claws|Wargear Options": { "Particle caster": n } } } }, n), n), []);
    const allBeamer = wraithPicks(n, { "Transdimensional beamer": n });
    assert.equal(allBeamer["Transdimensional beamer"], n);
    const mix = n === 3 ? { "Particle caster": 2, "Transdimensional beamer": 1 } : { "Particle caster": 4, "Transdimensional beamer": 2 };
    const mixed = wraithPicks(n, mix);
    assert.equal(mixed["Particle caster"], mix["Particle caster"]);
    assert.equal(mixed["Transdimensional beamer"], mix["Transdimensional beamer"]);
    assert.equal(Object.values(mixed).reduce((a, b) => a + b, 0), n);
    assert.deepEqual(C.loadoutIssues(u, C.getLoadout(u, { lo: { c: { "Wraith w/ claws": n }, p: { "Wraith w/ claws|Wargear Options": mix } } }, n), n), []);
    // one past the model count is cut back, whether it is all one gun or a mix of both
    const overOne = wraithPicks(n, { "Particle caster": n + 1 });
    assert.ok((overOne["Particle caster"] || 0) <= n);
    assert.ok(Object.values(overOne).reduce((a, b) => a + b, 0) <= n);
    const overMix = wraithPicks(n, { "Particle caster": n, "Transdimensional beamer": 1 });
    assert.ok(Object.values(overMix).reduce((a, b) => a + b, 0) <= n);
    assert.ok(!overMix["Particle caster"] || overMix["Particle caster"] <= n);
    assert.ok(!overMix["Transdimensional beamer"] || overMix["Transdimensional beamer"] <= n);
  }
  // a 3-model unit cannot keep 2 + 2; a 6-model unit can keep 3 + 3 and no more
  const three = wraithPicks(3, { "Particle caster": 2, "Transdimensional beamer": 2 });
  assert.ok(Object.values(three).reduce((a, b) => a + b, 0) <= 3);
  const six = wraithPicks(6, { "Particle caster": 3, "Transdimensional beamer": 3 });
  assert.equal(six["Particle caster"], 3);
  assert.equal(six["Transdimensional beamer"], 3);
  const sixOver = wraithPicks(6, { "Particle caster": 4, "Transdimensional beamer": 3 });
  assert.ok(Object.values(sixOver).reduce((a, b) => a + b, 0) <= 6);
});

test("the same per-model wording is not left as a unit-wide max of 1", () => {
  const cases = [
    ["necrons", "Canoptek Spyders", "Canoptek Spyder", 2, "Gloom prism", "Gloom prism"],
    ["necrons", "Canoptek Spyders", "Canoptek Spyder", 2, "Fabricator claw array", "Fabricator claw array"],
    ["necrons", "Canoptek Spyders", "Canoptek Spyder", 2, "Two particle beamers", "Two particle beamers"],
    ["astra-militarum", "Armoured Sentinels", "Armoured Sentinel", 2, "Hunter-killer missile", "Hunter-killer missile"],
    ["astra-militarum", "Scout Sentinels", "Scout Sentinel", 2, "Sentinel chainsaw", "Sentinel chainsaw"],
    ["genestealer-cults", "Armoured Sentinels", "Armoured Sentinel", 2, "Hunter-killer missile", "Hunter-killer missile"],
    ["drukhari", "Cronos", "Cronos", 2, "Spirit Vortex", "Spirit Vortex"],
    ["tyranids", "Carnifexes", "Carnifex", 2, "Bio-plasma", "Bio-plasma"],
    ["tyranids", "Carnifexes", "Carnifex", 2, "Spine banks", "Spine banks"],
    ["tyranids", "Ripper Swarms", "Ripper Swarm", 3, "Spinemaw", "Spinemaw"],
    ["leagues-of-votann", "Kapricus Defenders", "Kapricus Defender", 2, "Smoke launcher", "Smoke launcher"],
    ["imperial-agents", "Veteran Bike Squad", "Veteran Biker", 5, "Long Vigil melee weapon", "Long Vigil melee weapon", { "Veteran Biker Sergeant": 1, "Veteran Biker": 5 }, 6],
  ];
  for (const [fid, name, model, n, slot, opt, counts, unitN] of cases) {
    const u = P.factions.find((f) => f.id === fid).units.find((x) => x.n === name);
    const N = unitN || n;
    const key = `${model}|${slot}`;
    const lo = C.getLoadout(u, { lo: { c: counts || { [model]: n }, p: { [key]: { [opt]: n } } } }, N);
    assert.equal(lo.p[key][opt], n, `${name} ${opt} x${n}`);
    assert.deepEqual(C.loadoutIssues(u, lo, N), [], name);
    const over = C.getLoadout(u, { lo: { c: counts || { [model]: n }, p: { [key]: { [opt]: n + 1 } } } }, N);
    assert.ok((over.p[key][opt] || 0) <= n, `${name} ${opt} capped`);
  }
  // "1 model can be equipped with ..." stays a unit cap
  const mort = P.factions.find((f) => f.id === "adepta-sororitas").units.find((x) => x.n === "Mortifiers");
  const anchor = C.getLoadout(mort, { lo: { c: { Mortifier: 2 }, p: { "Mortifier|Anchorite Sarcophagus": { "Anchorite Sarcophagus": 2 } } } }, 2);
  assert.equal(anchor.p["Mortifier|Anchorite Sarcophagus"]["Anchorite Sarcophagus"], 1);
  const stealth = P.factions.find((f) => f.id === "tau-empire").units.find((x) => x.n === "Stealth Battlesuits");
  const beacon = C.getLoadout(stealth, { lo: { c: { "Stealth Shas'ui w/ burst cannon": 2, "Stealth Shas'ui w/ fusion blaster": 2, "Stealth Shas'vre": 1 }, p: { "*|Homing beacon": { "Homing beacon": 2 } } } }, 5);
  assert.equal(beacon.p["*|Homing beacon"]["Homing beacon"], 1);
  assert.ok(!stealth.lo.m.some((m) => (m[4] || []).some((sl) => sl[0] === "Homing beacon")), "Homing beacon is a single unit slot");
});

test("Accelerator Mandible (targets a friendly unit within 3\") is not a change to the Macrocytes profile", () => {
  const u = U("Canoptek Macrocytes"), wp = DS(u.n).wp.map((w) => w[0]);
  const lo = { c: { "Canoptek Macrocyte": 3, "Canoptek Macrocyte w/ atomiser beam": 1, "Canoptek Macrocyte w/ accelerator mandible": 1 }, p: { "Canoptek Macrocyte|Ranged weapon": { "Gauss scalpel": 3 } } };
  assert.deepEqual(C.entryStatMods(I.factions.necrons, { unit: u, lo, entry: {} }, [], wp), []);
});
