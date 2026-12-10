/* Dark Angels chapter units: datasheets from the Warhammer 40,000 app (40k.app v972, Oct 2026) via
   scraper/overrides/gwapp_datasheets.json; points stay MFM v1.5. Guards against the pre-codex secondary-source profiles. */
const test = require("node:test"), assert = require("node:assert");
const DS = require("../app/data/datasheets.json").factions["dark-angels"].units;
const P = require("../app/data/points.json").factions.find((f) => f.id === "dark-angels");
const wp = (u, w) => DS[u].wp.find((x) => x[0] === w)[2];

test("Lion El'Jonson: 11th-ed app datasheet", () => {
  const l = DS["Lion El'Jonson"];
  assert.deepEqual(l.s, { M: '8"', T: "10", SV: "2+", W: "16", LD: "5+", OC: "4" });
  assert.equal(l.inv, "4+");   // Update Log v1.7 (was 3+)
  assert.deepEqual(wp("Lion El'Jonson", "Fealty").map((p) => [p[0], p[2], p[4], p[5], p[6], p[7]]),
    [["Strike", "8", "12", "-4", "4", ["Lethal Hits"]], ["Sweep", "12", "6", "-3", "2", ["Cleave 2", "Sustained Hits 1"]]]);
  assert.deepEqual(wp("Lion El'Jonson", "Arma Luminis").map((p) => [p[1], p[2], p[4], p[5], p[6]]), [['18"', "4", "6", "-2", "2"], ['18"', "2", "10", "-3", "3"]]);
  const ab = l.ab.map((a) => a[0]);
  for (const a of ["The Emperor's Shield", "Dark Angels Bodyguard", "Master Strategist", "Martial Exemplar", "No Hiding from the Watchers"]) assert.ok(ab.includes(a), a);
  assert.ok(!ab.includes("The Watchers"));   // removed by Update Log v1.7
  assert.match(l.ab.find((a) => a[0] === "Martial Exemplar")[1], /Re-roll hit rolls of 1\.\n■ Re-roll wound rolls of 1/);
  assert.equal(P.units.find((u) => u.n === "Lion El'Jonson").t[0][2][0][1], 385);   // MFM v1.7 (Dec 9, 2026): 415 -> 385
});

test("DA chapter units no longer carry old T4/S4 profiles", () => {
  assert.equal(DS["Azrael"].s.T, "5");
  assert.equal(DS["Deathwing Knights"].s.T, "6");
  assert.equal(DS["Belial"].wp.find((w) => /storm bolter/i.test(w[0]))[2][0][4], "5");
  assert.ok(DS["Ravenwing Black Knights"].wp.some((w) => w[0] === "Grenade Launcher"));
  // Damned Legionnaires: a Space Marines unit since MFM v1.7 (was an Imperial Agents Legends ally); its 11th-ed datasheet is the app one (below)
  for (const [n, d] of Object.entries(DS)) if (!(P.units.find((u) => u.n === n) || {}).af && n !== "Damned Legionnaires") for (const w of d.wp) for (const p of w[2]) assert.ok(!(p[7].includes("Pistol") && p[4] === "4" && /bolt/i.test(w[0])), `${n} ${w[0]}`);
});

test("Deathwing Terminator chainfist strike profile has Hunter: Monster/Vehicle (app update)", () => {
  const c = wp("Deathwing Terminator Squad", "Chainfist");
  assert.deepEqual(c.map((p) => p[7]), [[], ["Hunter: Monster/Vehicle"]]);
});

test("Damned Legionnaires: GW app 11th-ed datasheet in every Space Marines chapter (app v995.1, Dec 2026)", () => {
  for (const fid of ["space-marines", "black-templars", "blood-angels", "dark-angels", "deathwatch", "space-wolves"]) {
    const d = require("../app/data/datasheets.json").factions[fid].units["Damned Legionnaires"];
    const u = require("../app/data/points.json").factions.find((f) => f.id === fid).units.find((x) => x.n === "Damned Legionnaires");
    assert.deepEqual(d.s, { M: '6"', T: "5", SV: "3+", W: "2", LD: "6+", OC: "1" }, fid);
    assert.equal(d.inv, "4+", fid);
    const w = (n) => d.wp.find((x) => x[0] === n)[2][0];
    assert.deepEqual([w("Boltgun")[2], w("Boltgun")[4], w("Boltgun")[5]], ["2", "5", "-1"], fid);
    assert.deepEqual([w("Meltagun")[5], w("Meltagun")[6]], ["-3", "D3+2"], fid);
    assert.deepEqual(d.wp.filter((x) => x[1] === "m").map((x) => x[0]).sort(), ["Blazing blade", "Chainsword", "Spectral weapon"], fid);
    assert.deepEqual(d.ab.map((a) => a[0]), ["Combat Squads", "Vengeful Spectres", "Aid Unlooked For"], fid);
    assert.ok(d.wa.some((a) => a[0] === "Legionnaire Banner"), fid);
    assert.deepEqual(u.t, [[1, 1, [[10, 165]]], [2, null, [[10, 180]]]], fid);   // MFM v1.7: 165, 2nd+ 180
    assert.equal(u.lo.mn, 10); assert.equal(u.lo.mx, 10);
    assert.ok(u.kw.includes("Explosives") && !u.kw.includes("Retinue") && !u.kw.includes("Damned Legionaires"), fid);
    for (const m of u.lo.m) for (const g of m[3]) assert.ok(d.wp.some((x) => x[0] === g), `${fid} ${m[0]} ${g}`);   // every loadout weapon has a profile
  }
});
