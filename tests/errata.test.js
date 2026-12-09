/* Official Update Log errata (MFM v1.7 balance update, Dec 9, 2026) laid over the app data by scraper/errata.py until the
   Warhammer 40,000 app export carries them; the per-faction "Update Log" army-rules card; the core-rules errata overlay. */
const test = require("node:test"), assert = require("node:assert");
const P = require("../app/data/points.json"), D = require("../app/data/datasheets.json"), R = require("../app/data/core_rules.json");
const fac = (id) => P.factions.find((f) => f.id === id);
const det = (fid, n) => fac(fid).dets.find((d) => d.n === n);
const st = (fid, dn, n) => det(fid, dn).st.find((s) => s[0] === n);
const enh = (fid, dn, n) => det(fid, dn).enh.find((e) => e[0] === n);
const ds = (fid, n) => D.factions[fid].units[n];
const rule = (fid, n) => (D.factions[fid].rules || []).find((r) => r[0] === n);

test("v1.7 errata: Strategic Commander army rule + faction ability, Tactical Leader replacements", () => {
  for (const fid of ["adeptus-mechanicus", "chaos-daemons", "death-guard", "world-eaters", "leagues-of-votann", "drukhari"])
    assert.match(rule(fid, "Strategic Commander")[1], /At the start of the battle round, if a model with this ability is your WARLORD, gain 1CP\./, fid);
  for (const [fid, n] of [["adeptus-mechanicus", "Belisarius Cawl"], ["adeptus-mechanicus", "Tech-Priest Dominus"], ["death-guard", "Mortarion"], ["death-guard", "Typhus"],
    ["world-eaters", "Angron"], ["world-eaters", "Lord on Juggernaut"], ["chaos-daemons", "Skarbrand"], ["leagues-of-votann", "Kâhl"], ["drukhari", "Lady Malys"]])
    assert.ok(ds(fid, n).fa.includes("Strategic Commander"), `${fid} ${n}`);
  for (const [fid, n, old] of [["death-guard", "Daemon Prince of Nurgle", "Fevered Strategist"], ["world-eaters", "Daemon Prince of Khorne", "Direct the Slaughter"],
    ["leagues-of-votann", "Ûthar the Destined", "Grim Efficiency"], ["chaos-daemons", "Kairos Fateweaver", "One Head Looks Forward"], ["drukhari", "Archon", "Devious Mastermind"]]) {
    const ab = ds(fid, n).ab;
    assert.ok(!ab.some((a) => a[0] === old), `${n}: ${old} replaced`);
    assert.match(ab.find((a) => a[0] === "Tactical Leader")[1], /core stratagem, that use is -1 CP/, n);
  }
});

test("v1.7 errata: Custodes, AdMech, Daemons, Death Guard, World Eaters, Votann detachment rules, stratagems and enhancements", () => {
  assert.match(st("adeptus-custodes", "Lions of the Emperor", "Unleash the Lions")[5], /EFFECT: One model remains in your unit .*CHARACTER model if your unit is an attached unit/s);
  assert.match(det("adeptus-mechanicus", "Skitarii Hunter Cohort").rule[1], /more than 12" from that enemy unit have Stealth until that unit has shot/);
  assert.match(st("death-guard", "Shamblerot Vectorium", "Shambling Wall")[5], /at the end of the Wound Rolls step.*A number of models in your POXWALKERS unit equal to that attack's D are destroyed/s);
  assert.match(ds("death-guard", "Lord of Contagion").ab.find((a) => a[0] === "Unholy Resilience")[1], /^\(Once per battle, per unit\)/);
  assert.match(ds("chaos-daemons", "Daemon Prince of Chaos").ab.find((a) => /^Prince of Darkness/.test(a[0]))[1], /shrouded/);
  assert.match(det("chaos-daemons", "Shadow Legion").rule[1], /SHADOW LEGION TZEENTCH units only\.\nIn your opponent's Shooting phase/);
  assert.match(ds("world-eaters", "Chaos Rhino").ab.find((a) => a[0] === "Meet Any Challenge")[1], /rapid disembark mode/);
  assert.match(ds("world-eaters", "Defiler").ab.find((a) => a[0] === "Unleash Wrath")[1], /within 12" of this model this phase/);
  const ua = st("leagues-of-votann", "Hearthfyre Arsenal", "Unwavering Accuracy");
  assert.equal(ua[1], 1); assert.match(ua[5], /BRÔKHYR\/IRONKIN STEELJACKS unit is selected to shoot/);
  assert.match(enh("leagues-of-votann", "Hearthfyre Arsenal", "Mantle of Elders")[2], /\[IGNORES COVER\]/);
  assert.match(enh("leagues-of-votann", "Persecution Prospect", "Writ of Acquisition")[2], /Hostile Acquisition.*\[ASSAULT\]/);
  assert.match(det("leagues-of-votann", "Persecution Prospect").rule[1], /^Friendly HERNKYN units have the following ability/);
});

test("v1.7 errata: renamed stratagems / enhancements carry their new text", () => {
  assert.equal(enh("drukhari", "Exhibition of Slaughter", "Prelude Performer")[2], 'SUCCUBUS model only. This unit has Scouts 8".');
  assert.deepEqual(st("drukhari", "Exhibition of Slaughter", "Archdisruptor Darts").slice(1, 3), [1, "Charge phase"]);
  assert.ok(!det("drukhari", "Exhibition of Slaughter").st.some((s) => s[0] === "Acrobatic Display"));
  assert.equal(st("tyranids", "Crusher Stampede", "Subdermal Cysts")[1], 2);
  assert.match(enh("tyranids", "Crusher Stampede", "Enhanced Senses (Upgrade)")[2], /CARNIFEXES unit only\. This unit has \+1 BS\./);
  assert.match(rule("drukhari", "Power from Pain")[1], /2 Pain tokens at the start of the battle/);
  assert.ok(ds("blood-angels", "Blood Angels Chaplain with Jump Pack"), "new MFM unit gets the Chaplain with Jump Pack datasheet");
});

test("every faction with Update Log changes has the official Update Log card (last army rule), no source-name leaks", () => {
  const withLog = Object.entries(D.factions).filter(([, f]) => (f.rules || []).some((r) => /^Update Log v\d/.test(r[0])));
  assert.ok(withLog.length >= 28, String(withLog.length));
  for (const [fid, f] of withLog) {
    const last = f.rules[f.rules.length - 1];
    assert.match(last[0], /^Update Log v\d+\.\d+ \(/, fid); assert.match(last[1], /\*\*ERRATA\*\*|\*\*FAQS\*\*/, fid);
    assert.doesNotMatch(last[1], /grimslate|<\/?(b|i|span|div)>/i, fid);
  }
  assert.match(rule("death-guard", D.factions["death-guard"].rules.slice(-1)[0][0])[1], /Shambling Wall - Effect Section/);
});

test("core rules: Update Log errata boxes on the numbered rules + the Rules Update Log chapter", () => {
  const sec = (n) => R.sections.find((s) => s.n === n);
  assert.match(sec("24.18").h, /class="faq"><div class="faq-h">Errata · Update Log v1\.7/);
  assert.match(sec("24.18").h, /If that unit has <b>Stealth<\/b>, <b>\[Ignores Cover\]<\/b> has no effect/);
  const ch = R.sections.find((s) => s.id === "rules-update-log");
  assert.ok(ch && ch.l === 2 && ch.p === 0);
  const faq = R.sections.find((s) => s.id === "rules-update-log-faqs");
  assert.ok(faq && R.sections[faq.p] === ch && (faq.h.match(/class="q"/g) || []).length >= 80);
  assert.equal(R.source.length, 2); assert.equal(R.errata_source.version, "v1.7");
});
