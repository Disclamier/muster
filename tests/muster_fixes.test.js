/* Verified Muster data fixes: wargear legality (loadouts) and unit/weapon profiles.
   The daily build reapplies scraper/overrides/curated_datasheets.json, so these checks lock the published data. */
const test = require("node:test"), assert = require("node:assert");
const C = require("../app/js/core.js"), P = require("../app/data/points.json"), D = require("../app/data/datasheets.json");
const unit = (f, n) => P.factions.find((x) => x.id === f).units.find((u) => u.n === n);
const ds = (f, n) => D.factions[f].units[n];
const wp = (f, n, w) => ds(f, n).wp.find((x) => C.norm(x[0]) === C.norm(w));
const chapters = ["space-marines", "black-templars", "blood-angels", "dark-angels", "deathwatch", "space-wolves"];

test("Mortifiers: any model may replace buzz-blades / heavy bolters; Anchorite Sarcophagus stays 1 per unit", () => {
  const u = unit("adepta-sororitas", "Mortifiers");
  const lo = C.getLoadout(u, { lo: { c: { Mortifier: 2 }, p: {
    "Mortifier|Melee Weapons": { "Twin Penitent Flails": 2 },
    "Mortifier|Ranged Weapons": { "2 Mortifier Flamers": 2 },
    "Mortifier|Anchorite Sarcophagus": { "Anchorite Sarcophagus": 2 },
  } } }, 2);
  assert.equal(lo.p["Mortifier|Melee Weapons"]["Twin Penitent Flails"], 2);
  assert.equal(lo.p["Mortifier|Ranged Weapons"]["2 Mortifier Flamers"], 2);
  assert.equal(lo.p["Mortifier|Anchorite Sarcophagus"]["Anchorite Sarcophagus"], 1);
  const mix = C.getLoadout(u, { lo: { c: { Mortifier: 2 }, p: {
    "Mortifier|Melee Weapons": { "Penitent Buzz-Blade and Penitent Flail": 2 },
    "Mortifier|Ranged Weapons": { "Heavy Bolter and Mortifier Flamer": 2 },
  } } }, 2);
  assert.equal(mix.p["Mortifier|Melee Weapons"]["Penitent Buzz-Blade and Penitent Flail"], 2);
  assert.equal(mix.p["Mortifier|Ranged Weapons"]["Heavy Bolter and Mortifier Flamer"], 2);
  assert.deepEqual(C.loadoutIssues(u, mix, 2), []);
});

test("Troupe: Player with Neuro Disruptor may take Harlequin's Special Weapon on every such model", () => {
  for (const fid of ["aeldari", "drukhari"]) {
    const u = unit(fid, "Troupe");
    const lo = C.getLoadout(u, { lo: { c: {
      "Lead Player": 1, "Player with Neuro Disruptor": 2, "Player with Harlequin's Blade": 2,
    }, p: { "Player with Neuro Disruptor|Weapon": { "Harlequin's Special Weapon": 2 } } } }, 5);
    assert.equal(lo.c["Player with Neuro Disruptor"], 2, fid);
    assert.equal(lo.p["Player with Neuro Disruptor|Weapon"]["Harlequin's Special Weapon"], 2, fid);
    assert.deepEqual(C.loadoutIssues(u, lo, 5), [], fid);
  }
});

test("Death Company Marines: Eviscerator / Grenade Launcher scale 1 per 5, one alternate melee, one pistol swap, Heavy Bolt Pistol default", () => {
  const u = unit("blood-angels", "Death Company Marines");
  const evis = u.lo.m.find((m) => m[0] === "Death Company Marine w/Eviscerator");
  const gl = u.lo.m.find((m) => m[0] === "Death Company Marine w/ Bolt Rifle and Grenade Launcher");
  const alt = u.lo.m.find((m) => m[0] === "Death Company Marine w/ alternate weapons");
  assert.deepEqual(evis[3], ["Eviscerator", "Heavy Bolt Pistol"]);
  assert.deepEqual(alt[3], ["Heavy Bolt Pistol"]);
  assert.equal(alt[2], 1);
  assert.ok(!evis[4].length && !(alt[4] || []).some((sl) => sl[0] === "Replace Pistol"));

  let lo = C.getLoadout(u, null, 5);
  assert.deepEqual(C.loadoutLines(u, lo).map(C.loadoutText), ["5x Death Company Marine w/ Chainsword and Heavy Bolt Pistol: Heavy Bolt Pistol, Chainsword"]);

  lo = C.getLoadout(u, { lo: { c: {
    "Death Company Marine w/Eviscerator": 2,
    "Death Company Marine w/ alternate weapons": 2,
    "Death Company Marine w/ Bolt Rifle and Grenade Launcher": 2,
    "Death Company Marine w/ Chainsword and Heavy Bolt Pistol": 0,
  }, p: { "*|Replace Heavy Bolt Pistol": { "Inferno Pistol": 1, "Hand flamer": 1 } } } }, 5);
  assert.equal(lo.c["Death Company Marine w/Eviscerator"], 1);
  assert.equal(lo.c["Death Company Marine w/ alternate weapons"], 1);
  assert.equal(lo.c["Death Company Marine w/ Bolt Rifle and Grenade Launcher"], 1);
  const pistols = lo.p["*|Replace Heavy Bolt Pistol"] || {};
  assert.equal(Object.values(pistols).reduce((a, b) => a + b, 0), 1);

  lo = C.getLoadout(u, { lo: { c: {
    "Death Company Marine w/Eviscerator": 2,
    "Death Company Marine w/ Bolt Rifle and Grenade Launcher": 2,
    "Death Company Marine w/ Chainsword and Heavy Bolt Pistol": 6,
  } } }, 10);
  assert.equal(lo.c["Death Company Marine w/Eviscerator"], 2);
  assert.equal(lo.c["Death Company Marine w/ Bolt Rifle and Grenade Launcher"], 2);
  assert.equal(C.setModelCount(u, lo, "Death Company Marine w/Eviscerator", 3, 10).c["Death Company Marine w/Eviscerator"], 2);
});

test("Militarum Tempestus Command Squad: special weapons unique per unit; one Medi-pack", () => {
  const u = unit("astra-militarum", "Militarum Tempestus Command Squad");
  assert.equal(u.lo.m.filter((m) => /Medi-pack/.test(m[0])).length, 1);
  const lo = C.getLoadout(u, { lo: { c: {
    "Tempestor Prime": 1, "Tempestus Scion": 4,
  }, p: { "Tempestus Scion|Hot-shot Lasgun": { "Plasma gun": 4 } } } }, 5);
  assert.equal(lo.p["Tempestus Scion|Hot-shot Lasgun"]["Plasma gun"], 1);
  const mix = C.getLoadout(u, { lo: { c: { "Tempestor Prime": 1, "Tempestus Scion": 4 }, p: {
    "Tempestus Scion|Hot-shot Lasgun": { Flamer: 1, "Grenade launcher": 1, Meltagun: 1, "Plasma gun": 1 },
  } } }, 5);
  assert.deepEqual(mix.p["Tempestus Scion|Hot-shot Lasgun"], { Flamer: 1, "Grenade launcher": 1, Meltagun: 1, "Plasma gun": 1 });
  assert.deepEqual(C.loadoutIssues(u, mix, 5), []);
  const medi = C.getLoadout(u, { lo: { c: {
    "Tempestor Prime": 1, "Tempestus Scion": 2, "Tempestus Scion w/ Medi-pack": 2,
  } } }, 5);
  assert.equal(medi.c["Tempestus Scion w/ Medi-pack"], 1);
});

test("Stealth Battlesuits: one Homing beacon per unit across Shas'ui loadouts", () => {
  const u = unit("tau-empire", "Stealth Battlesuits");
  const lo = C.getLoadout(u, { lo: { c: {
    "Stealth Shas'ui w/ burst cannon": 2, "Stealth Shas'ui w/ fusion blaster": 2, "Stealth Shas'vre": 1,
  }, p: { "*|Homing beacon": { "Homing beacon": 2 } } } }, 5);
  assert.equal(lo.p["*|Homing beacon"]["Homing beacon"], 1);
});

test("Tempestus Scions: one vox-caster path, max 1 per unit", () => {
  const u = unit("astra-militarum", "Tempestus Scions");
  assert.ok(!u.lo.m.some((m) => /Vox-caster/.test(m[0])));
  for (const n of [5, 10]) {
    const lo = C.getLoadout(u, { lo: { c: { Tempestor: 1, "Tempestus Scion": n - 1 }, p: {
      "Tempestus Scion|Hot-shot lasgun": { "hot-shot laspistol + vox-caster": 2 },
    } } }, n);
    assert.equal(lo.p["Tempestus Scion|Hot-shot lasgun"]["hot-shot laspistol + vox-caster"], 1, String(n));
  }
});

test("Blood Angels Chaplain with Jump Pack has Inferno Pistol, not the generic Absolvor Bolt Pistol", () => {
  const d = ds("blood-angels", "Blood Angels Chaplain with Jump Pack");
  assert.ok(!d.wp.some((w) => /Absolvor/i.test(w[0])));
  assert.deepEqual(wp("blood-angels", "Blood Angels Chaplain with Jump Pack", "Inferno Pistol")[2][0],
    [null, '9"', "1", "3+", "8", "-3", "D3+2", ["Close-quarters", "Melta 1"]]);
  assert.deepEqual(unit("blood-angels", "Blood Angels Chaplain with Jump Pack").lo.m[0][3], ["Inferno Pistol", "Crozius Arcanum"]);
  assert.equal(wp("space-marines", "Chaplain with Jump Pack", "Absolvor Bolt Pistol")[0], "Absolvor Bolt Pistol");
  assert.equal(wp("blood-angels", "Chaplain with Jump Pack", "Absolvor Bolt Pistol")[0], "Absolvor Bolt Pistol");
});

test("profile fixes: Helbrute, Fortis, Spectrus, Blood Angels captains, Thunderhawk, Astraeus", () => {
  assert.equal(wp("thousand-sons", "Helbrute", "Twin autocannon")[2][0][5], "-2");
  assert.deepEqual(wp("deathwatch", "Fortis Kill Team", "Pyreblaster")[2][0].slice(2, 8), ["3", "N/A", "5", "-1", "1", ["Blast 1", "Torrent"]]);
  assert.deepEqual(wp("deathwatch", "Spectrus Kill Team", "Instigator bolt carbine")[2][0].slice(2, 4), ["2", "2+"]);
  assert.equal(wp("blood-angels", "Blood Angels Captain", "Relic Weapon")[2][0][4], "6");
  assert.equal(wp("blood-angels", "Death Company Captain with Jump Pack", "Relic Weapon")[2][0][4], "6");
  assert.equal(wp("blood-angels", "Death Company Captain with Jump Pack", "Heavy Bolt Pistol")[2][0][4], "5");
  for (const fid of chapters) {
    if (!D.factions[fid].units["Thunderhawk Gunship"]) continue;
    assert.equal(ds(fid, "Thunderhawk Gunship").s.M, '14"', fid);
    assert.deepEqual(wp(fid, "Thunderhawk Gunship", "Thunderhawk heavy cannon")[2][0].slice(2, 8), ["10", "3+", "10", "-2", "3", ["Blast 2"]], fid);
    assert.deepEqual(wp(fid, "Thunderhawk Gunship", "Turbo-laser destructor")[2][0].slice(2, 8), ["3", "3+", "20", "-4", "D6+6", ["Blast 2"]], fid);
    assert.equal(wp(fid, "Thunderhawk Gunship", "Lascannon")[2][0][6], "D3+3", fid);
    assert.equal(wp(fid, "Astraeus", "Twin macro-accelerator cannon")[2][0][4], "10", fid);
    assert.equal(wp(fid, "Astraeus", "Astraeus las-ripper")[2][0][2], "2", fid);
  }
});
