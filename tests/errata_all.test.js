/* Update Log v1.7 errata applied to the structured data of EVERY army (scraper/errata.py + overrides/errata.json):
   datasheet abilities, weapon profiles + keywords, keywords, core abilities, invulnerable saves, transport, unit
   composition, stratagems (CP / sections), enhancements, detachment and army rules - spot checks per faction - and
   the idempotency guard: re-applying the layer to the published data changes nothing (a later app export that already
   carries an erratum is never edited twice). */
const test = require("node:test"), assert = require("node:assert");
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const P = require("../app/data/points.json"), D = require("../app/data/datasheets.json");
const fac = (id) => P.factions.find((f) => f.id === id);
const det = (fid, n) => fac(fid).dets.find((d) => d.n === n);
const st = (fid, dn, n) => det(fid, dn).st.find((s) => s[0] === n);
const enh = (fid, dn, n) => det(fid, dn).enh.find((e) => e[0] === n);
const ds = (fid, n) => D.factions[fid].units[n];
const unit = (fid, n) => fac(fid).units.find((u) => u.n === n);
const rule = (fid, n) => (D.factions[fid].rules || []).find((r) => r[0] === n);
const ab = (fid, u, n) => (ds(fid, u).ab.find((a) => a[0] === n) || [])[1];
const wp = (fid, u, w) => ds(fid, u).wp.find((x) => x[0] === w)[2];
const prof = (fid, u, w, p) => wp(fid, u, w).find((x) => x[0] === p);
const TL = /core stratagem, that use is -1 CP/;

test("Strategic Commander army rule + faction ability on every army the Update Log names", () => {
  const sc = {
    "adepta-sororitas": "Morvenn Vahl", "imperial-agents": "Watch Master", "astra-militarum": "Ursula Creed", aeldari: "Prince Yriel",
    "chaos-knights": "Knight Tyrant", "imperial-knights": "Knight Paladin", "genestealer-cults": "Patriarch", "grey-knights": "Grand Master Voldus",
    "chaos-space-marines": "Red Corsairs Reave-captain", "emperors-children": "Fulgrim", necrons: "The Silent King", "tau-empire": "Commander Shadowsun",
    "thousand-sons": "Magnus the Red", tyranids: "Tervigon", drukhari: "Archon", "death-guard": "Typhus",
  };
  for (const [fid, u] of Object.entries(sc)) {
    assert.match(rule(fid, "Strategic Commander")[1], /if a model with this ability is your WARLORD, gain 1CP/, fid);
    assert.ok(ds(fid, u).fa.includes("Strategic Commander"), `${fid} ${u}`);
  }
  for (const [fid, u, old] of [["adepta-sororitas", "Canoness", "Sacred Command"], ["imperial-agents", "Inquisitor Coteaz", "Spy Network"],
    ["astra-militarum", "Lord Solar Leontus", "The Lord Solar"], ["aeldari", "Eldrad Ulthran", "Diviner of the Futures"], ["imperial-knights", "Canis Rex", "Legendary Freeblade"],
    ["genestealer-cults", "Nexos", "Battlefield Analysis"], ["grey-knights", "Grand Master in Nemesis Dreadknight", "Warrior Strategist"],
    ["chaos-space-marines", "Abaddon the Despoiler", "Dark Destiny"], ["chaos-space-marines", "Chaos Lord with Jump Pack", "Lord of Chaos"],
    ["necrons", "Overlord", "My Will Be Done"], ["tau-empire", "Kroot War Shaper", "War Leader"], ["tyranids", "The Swarmlord", "Hive Commander"]]) {
    assert.ok(!ab(fid, u, old), `${u}: ${old} replaced`);
    assert.match(ab(fid, u, "Tactical Leader"), TL, u);
  }
});

test("Imperium: Sororitas, Agents, Astra Militarum, Knights", () => {
  assert.match(rule("imperial-agents", "Assigned Agents")[1], /^If your Army Faction is AGENTS OF THE IMPERIUM, then in the Select Detachment Rules step/);
  assert.match(rule("astra-militarum", "Voice Of Command")[1], /Orders cannot be issued to Battle-shocked units\.\n/);
  assert.doesNotMatch(rule("astra-militarum", "Voice Of Command")[1], /ceases to affect that unit/);
  assert.ok(unit("astra-militarum", "Commissar Yarrick").kw.includes("Commissar") && unit("astra-militarum", "Commissar Graves").kw.includes("Commissar"));
  assert.ok(!ab("astra-militarum", "Commissar Yarrick", "Hero of Hades Hive"));
  assert.match(ab("astra-militarum", "Commissar Yarrick", "Counterstrategist"), /surge move of up to D6"/);
  assert.match(ab("astra-militarum", "Commissar Graves", "Mechanised Spearhead"), /within 12"/);
  assert.match(ab("astra-militarum", "Commissar Graves on Foot", "Rush Them!"), /\+1 to advance\/charge rolls/);
  assert.doesNotMatch(ab("astra-militarum", "Cadian Shock Troops", "Unit Composition"), /become separate/);
  assert.match(enh("astra-militarum", "Combined Arms", "Drill Commander")[2], /TITANIC units/);
  assert.match(det("astra-militarum", "Recon Element").rule[1], /more than 12" from that enemy unit have Stealth until that unit has shot/);
  assert.match(det("astra-militarum", "Abhuman Auxiliaries").rule[1], /Enemy Position Identified \(Once per phase, per army\)/);
  assert.match(det("astra-militarum", "Designation Force").rule[1], /within 24"\. That enemy unit is designated[\s\S]*Enemy Position Identified/);
  assert.doesNotMatch(det("astra-militarum", "Designation Force").rule[1], /RECON tag/);   // v1.7 (Update Log + GW app) dropped the detachment tag sentence
  assert.match(rule("imperial-knights", "Code Chivalric")[1], /you gain 1CP, or 2CP if you randomly selected/);
  for (const fid of ["imperial-knights", "chaos-knights"]) assert.match(rule(fid, "Super-heavy Walker")[1], /MOBILE keyword until that move ends/);
  assert.match(ab("imperial-knights", "Knight Castellan", "Ion Aegis (Aura)"), /ARMIGER units within 6" of this unit have Feel No Pain 6\+/);
  assert.deepEqual(prof("imperial-knights", "Knight Paladin", "Reaper chainsword", "sweep").slice(1, 7), ["Melee", "15", "3+", "9", "-3", "2"]);
  assert.deepEqual(prof("imperial-knights", "Knight Castellan", "Plasma decimator", "supercharge"), ["supercharge", '36"', "D6+3", "3+", "10", "-4", "3", ["Blast", "Hazardous"]]);
  assert.deepEqual(wp("imperial-knights", "Knight Valiant", "Conflagration cannon")[0].slice(1), ['18"', "D6+6", "N/A", "10", "-2", "2", ["Torrent"]]);
  assert.match(ab("imperial-knights", "Acastus Knight Porphyrion", "A Class of Their Own"), /cannot be given an enhancement/);
  assert.match(ab("adepta-sororitas", "Junith Eruita", "Tactical Leader"), TL);
});

test("Adeptus Astartes codex + chapter supplements", () => {
  for (const fid of ["space-marines", "blood-angels", "dark-angels", "space-wolves", "black-templars"]) {
    assert.ok(!wp(fid, "Aggressor Squad", "Auto Boltstorm Gauntlets")[0][7].includes("Close-quarters"), fid);
    assert.ok(wp(fid, "Chaplain on Bike", "Twin Bolt Rifle")[0][7].includes("Assault"), fid);
    assert.equal(wp(fid, "Land Raider Crusader", "Multi-melta")[0][6], "D3+2", fid);
    assert.equal(wp(fid, "Outrider Squad", "Twin Bolt Rifle")[0][3], "3+", fid);
  }
  assert.ok(unit("space-marines", "Chief Librarian Tigurius").kw.includes("Imperium"));
  assert.match(det("space-marines", "Medusa's Wrath").rule[1], /Restrictions: Your army can include IRON HANDS units/);
  assert.doesNotMatch(st("space-marines", "Medusa's Wrath", "Methodical Brutality")[5], /VEHICLE unit, have \+1 to wound/);
  assert.match(det("space-marines", "Shadowmark Talon").rule[1], /^In your opponent's Shooting phase[\s\S]*RAVEN GUARD units/);
  assert.match(det("space-marines", "Blade of Ultramar").rule[1], /ULTRAMARINES units, but it cannot include/);
  assert.match(det("space-wolves", "Deathwatch Support").rule[1], /up to one DEATHWATCH KILL TEAM unit and up to one DEATHWATCH CHARACTER unit/);
  assert.doesNotMatch(det("space-wolves", "Deathwatch Support").rule[1], /500 points/);
  assert.doesNotMatch(ab("black-templars", "Chaplain Grimaldus", "Faithful Cenobytes"), /also destroyed/);
  assert.match(det("blood-angels", "Angelic Inheritors").rule[1], /^Friendly ADEPTUS ASTARTES CHARACTER units/);
  assert.ok(prof("blood-angels", "Chief Librarian Mephiston", "Plasma pistol", "supercharge")[7].includes("Hazardous"));
  assert.ok(wp("blood-angels", "Death Company Dreadnought", "Twin heavy bolter")[0][7].includes("Rapid Fire 2"));
  const lion = ds("dark-angels", "Lion El'Jonson");
  assert.equal(lion.inv, "4+"); assert.ok(!lion.ab.some((a) => a[0] === "The Watchers"));
  assert.match(ab("dark-angels", "Lion El'Jonson", "The Emperor's Shield"), /3\+ InSv/);
  assert.match(ab("dark-angels", "Ravenwing Darkshroud", "Icon of Old Caliban"), /friendly ADEPTUS ASTARTES unit/);
  assert.match(rule("dark-angels", "The Deathwing")[1], /TERMINATOR units \(excluding DEATHWATCH TERMINATOR SQUAD\)/);
  assert.ok(prof("deathwatch", "Deathwatch Veterans", "Combi-weapon", "Damnatus")[7].includes("Melta 2"));
  assert.ok(!prof("deathwatch", "Deathwatch Veterans", "Combi-weapon", "Purgatus")[7].includes("Melta 2"));
  for (const fid of ["deathwatch", "space-marines", "imperial-agents"]) {   // the Kill Team copy (an ally copy in every army) carries the combi-weapon errata too
    assert.ok(prof(fid, "Deathwatch Kill Team", "Combi-weapon", "Damnatus")[7].includes("Melta 2"), fid);
    assert.ok(!prof(fid, "Deathwatch Kill Team", "Combi-weapon", "Purgatus")[7].includes("Melta 2"), fid);
  }
  assert.deepEqual(wp("deathwatch", "Deathwatch Terminator Squad", "Plasma cannon").map((p) => p[4]), ["7", "8"]);
  const tk = unit("deathwatch", "Talonstrike Kill Team");
  assert.ok(tk.kw.includes("Tacticus") && tk.kw.includes("Gravis"));
  assert.deepEqual(tk.lo.m.slice(0, 3).map((m) => [m[0], m[1], m[2]]), [["Kill Team Sergeant w/ Jump Pack", 1, 1], ["Heavy Intercessor w/ assault bolter", 5, 5], ["Intercessor w/ heavy bolt pistol and Jump Pack", 4, 4]]);
  assert.match(ab("space-wolves", "Logan Grimnar", "High King of Fenris"), /Adeptus Astartes/);
  assert.match(enh("space-wolves", "Saga of the Beastslayer", "Wolf-Touched")[2], /^ADEPTUS ASTARTES INFANTRY model only/);
  assert.match(det("space-wolves", "Champions of Fenris").rule[1], /SPACE WOLVES units, but it cannot include/);
  assert.equal(wp("space-wolves", "Wolf Scouts", "Combat Knife")[0][4], "5");
});

test("Xenos: Aeldari, Genestealer Cults, Necrons, Orks, T'au, Tyranids", () => {
  assert.equal(st("aeldari", "Devoted of Ynnead", "Parting the Veil")[1], 1);
  assert.match(det("aeldari", "Devoted of Ynnead").rule[1], /normal move of up to 7"/);
  assert.match(rule("aeldari", "Agile Manoeuvres")[1], /STAR ENGINES\n\nTRIGGER: When an eligible VEHICLE unit from your army is selected to make a Normal move\.\n\nEFFECT: Until the end of the phase, add D6\+1"/);
  assert.match(ds("aeldari", "Wave Serpent").tr, /^This model has a transport capacity of 12 AELDARI INFANTRY models/);
  assert.match(ab("aeldari", "Wraithknight", "Relentless Fusillade"), /fall-back move does not prevent/);
  assert.deepEqual(wp("aeldari", "Wraithknight with Ghostglaive", "Titanic Ghostglaive"), [[null, "Melee", "8", "3+", "14", "-3", "5", ["Cleave 2", "Devastating Wounds"]]]);
  assert.deepEqual(wp("aeldari", "Wraithknight", "Suncannon")[0].slice(2), ["8", "3+", "10", "-3", "3", ["Blast 2"]]);
  assert.match(ab("aeldari", "Warlock", "Runes of Fortune (Psychic)"), /subtract 1 from the Charge roll/);
  assert.match(ab("aeldari", "Starweaver", "Acrobatic Escape"), /\+1 to those hazard rolls/);
  assert.ok(ds("genestealer-cults", "Benefictus").cr.includes("Support") && !ds("genestealer-cults", "Benefictus").cr.includes("Leader"));
  assert.match(rule("genestealer-cults", "Cult Ambush")[1], /Aberrants---\*\*\n5 models = 3 Resurgence Points/);
  assert.match(rule("genestealer-cults", "Cult Ambush")[1], /subsequent turn \(including in your first turn\)/);
  assert.equal(st("genestealer-cults", "Host of Ascension", "Primed and Readied")[1], 1);
  assert.match(st("genestealer-cults", "Outlander Claw", "Close-Range Shoot-Out")[5], /\[SUSTAINED HITS 1\]/);
  assert.match(ab("genestealer-cults", "Primus", "Cult Demagogue"), /re-roll the Hit roll/);
  assert.deepEqual(wp("genestealer-cults", "Patriarch", "Patriarch's claws")[0].slice(2), ["5", "2+", "6", "-2", "3", ["Devastating Wounds", "Twin-linked"]]);
  assert.match(rule("necrons", "Reanimation Protocols")[1], /^If your Army Faction is NECRONS, in your Command phase/);
  assert.match(det("necrons", "Cursed Legion").rule[1], /NEKROSOR AMMENTAR models have Strategic Commander/);
  assert.match(ab("necrons", "Annihilation Barge", "Malevolent Arcing"), /after this model has shot/);
  assert.match(st("orks", "Runt Swarm", "Grot Shields")[5], /EFFECT: When an enemy unit is making attacks, at the end of the Hit Rolls step/);
  assert.match(st("orks", "Wreckas", "Grab It")[5], /embark within a Transport/i);
  assert.match(det("tau-empire", "Auxiliary Cadre").rule[1], /PATHFINDER TEAM[\s\S]*within 9" of this unit/);
  assert.match(st("tau-empire", "Auxiliary Cadre", "Alien Expertise")[5], /^WHEN: Your Movement phase, when a friendly KROOT\/VESPID STINGWINGS unit ends an advance move\.\n/);
  assert.match(st("tau-empire", "Kauyon", "Photon Grenades")[5], /subtract 1 from Charge rolls[\s\S]*RESTRICTION/);
  assert.deepEqual(wp("tyranids", "Hive Tyrant", "Heavy venom cannon")[0].slice(1), ['36"', "2", "2+", "12", "-3", "D3+3", []]);
  assert.deepEqual(wp("tyranids", "Carnifexes", "Carnifex scything talons")[0].slice(3, 7), ["3+", "9", "-2", "3"]);
  assert.ok(wp("tyranids", "Harpy", "Twin stranglethorn cannon")[0][7].includes("Blast 2"));
  assert.match(ab("tyranids", "Venomthropes", "Foul Spores"), /shrouded/);
});

test("Chaos: Knights, CSM, Thousand Sons, Emperor's Children", () => {
  assert.match(rule("chaos-knights", "Harbingers of Dread")[1], /first, second and fourth battle rounds[\s\S]*\*\*1 - Despair\*\*\nIn your Command phase/);
  assert.match(det("chaos-knights", "Bastions of Tyranny").rule[1], /below starting strength have \+1 to hit rolls/);
  assert.match(st("chaos-knights", "Helhunt Lance", "Flush the Quarry")[5], /EFFECT: Your WAR DOG units have MOBILE\.$/);
  assert.match(det("chaos-knights", "Houndpack Lance").rule[1], /CHARACTER keyword and the Strategic Commander army rule/);
  assert.deepEqual(st("chaos-knights", "Lords of Dread", "Claimed for the Dark Gods").slice(2, 3), ["Movement phase"]);
  assert.match(st("chaos-knights", "Lords of Dread", "Claimed for the Dark Gods")[5], /^WHEN: End of your Movement phase\.\n/);
  assert.match(enh("chaos-knights", "Traitoris Lance", "Malevolent Heraldry")[2], /-1 Ld/);
  assert.deepEqual(prof("chaos-knights", "Knight Ruinator", "Fellbore", "strike")[7], ["Anti-Monster 2+", "Anti-Vehicle 2+"]);
  assert.match(ab("chaos-knights", "Knight Tyrant", "Infernal Aegis (Aura)"), /Feel No Pain 6\+/);
  assert.match(st("chaos-space-marines", "Deceptors", "Scrambled Coordinates")[5], /^WHEN: Start of your opponent's Movement phase\.\n/);
  assert.match(enh("chaos-space-marines", "Deceptors", "Soul Link")[2], /soul-linked/);
  assert.match(st("chaos-space-marines", "Fellhammer Siege-host", "Siegecraft")[5], /subtract 1 from the Charge roll/);
  assert.equal(wp("chaos-space-marines", "Nemesis Claw", "Close combat weapon")[0][4], "5");
  // Close combat weapon S5 / Combi-weapon S5 AP-1 on every Codex: Chaos Space Marines datasheet carrying them (Legends and cultists too)
  for (const u of ["Chaos Lord on Juggernaut", "Cultist Firebrand", "Dark Commune", "Cultist Mob with Firearms", "Traitor Guardsmen Squad", "Fellgor Beastmen", "Legionaries"])
    assert.equal(wp("chaos-space-marines", u, "Close combat weapon")[0][4], "5", u);
  for (const u of ["Chaos Lord on Bike", "Exalted Champion", "Sorcerer on Disc of Tzeentch", "Chaos Rhino", "Chosen"])
    assert.deepEqual(wp("chaos-space-marines", u, "Combi-weapon")[0].slice(4, 6), ["5", "-1"], u);
  // Legends mounted Lords/Sorcerers: Combi-weapon BS 4+ (GW Legends datasheets = New Recruit = Wahapedia 11e); the Sorcerer mounts were 2+ in the secondary source
  for (const u of ["Sorcerer on Bike", "Sorcerer on Disc of Tzeentch", "Sorcerer on Steed of Slaanesh", "Sorcerer on Palanquin of Nurgle", "Chaos Lord on Bike", "Chaos Lord on Juggernaut"])
    assert.equal(wp("chaos-space-marines", u, "Combi-weapon")[0][3], "4+", u);
  assert.match(ab("thousand-sons", "Daemon Prince of Tzeentch", "Glamour of Tzeentch (Aura, Psychic)"), /shrouded/);
  assert.match(ab("thousand-sons", "Defiler", "Destroyer of Futures"), /Fire Overwatch\/Counteroffensive/);
  assert.match(det("thousand-sons", "Hexwarp Thrallband").rule[1], /\(excluding VEHICLE models\) is wholly within/);
  assert.match(enh("thousand-sons", "Grand Coven", "Umbralefic Crystal")[2], /■ If this unit is on the battlefield, place this unit in strategic reserves/);
  assert.ok(ds("emperors-children", "Daemon Prince of Slaanesh with Wings").fa.includes("Strategic Commander"));
});

test("errata layer is idempotent: re-applying it to the published data changes nothing and misses nothing", () => {
  const out = JSON.parse(execFileSync("python3", [path.join(__dirname, "..", "scraper", "errata_selftest.py")], { encoding: "utf8" }));
  assert.deepEqual(out.applied, []); assert.deepEqual(out.missed, []);
  assert.ok(out.already >= 400 && out.factions >= 28, JSON.stringify({ already: out.already, factions: out.factions }));
});
