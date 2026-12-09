/* Datasheet invulnerable saves written as a full sentence ("This model has a 5+ invulnerable save against ranged
   attacks.") are shortened at build time (scraper/build_data.py normalize_inv) to the short value + condition form the
   Space Marines Judiciar already used ("4+ (against melee attacks only)"), so the InSv column fits on a phone. */
const test = require("node:test"), assert = require("node:assert");
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const D = require("../app/data/datasheets.json").factions;

test("every faction: no invulnerable save is a sentence; Chaos Knights / War Dogs / Astraeus show 5+ (against ranged attacks only)", () => {
  let ranged = 0;
  for (const [fid, f] of Object.entries(D)) for (const [n, u] of Object.entries(f.units)) {
    for (const v of [u.inv, ...(u.sx || []).map((x) => x[2])]) {
      if (!v) continue;
      assert.doesNotMatch(String(v), /invulnerable save/i, `${fid} ${n}: ${v}`);
      assert.ok(String(v).length <= 32, `${fid} ${n}: ${v}`);
      if (v === "5+ (against ranged attacks only)") ranged++;
    }
  }
  assert.ok(ranged >= 130, `ranged-only 5+ datasheets: ${ranged}`);
  for (const [fid, n] of [["chaos-knights", "Knight Tyrant"], ["chaos-knights", "War Dog Karnivore"], ["chaos-daemons", "Chaos Acastus Knight Porphyrion"], ["space-marines", "Astraeus"]])
    assert.equal(D[fid].units[n].inv, "5+ (against ranged attacks only)", `${fid} ${n}`);
  assert.equal(D["space-marines"].units["Judiciar"].inv, "4+ (against melee attacks only)");
  assert.equal(D["space-wolves"].units["Hounds of Morkai"].inv, "6+ (4+ against Psychic Attacks)");
});

test("short_inv: sentence forms -> short value, other values untouched", () => {
  const py = `import sys, json; sys.path.insert(0, ${JSON.stringify(path.join(__dirname, "..", "scraper"))}); import build_data as b
print(json.dumps([b.short_inv(x) for x in ["This model has a 5+ invulnerable save against ranged attacks.", "This unit has a 4+ invulnerable save against melee attacks.",
 "Models in this unit have a 6+ invulnerable save. This invulnerable save is improved to 4+ against\\u00a0Psychic Attacks.", "4+", "2+*", "5+ (against ranged attacks only)", None]]))`;
  const out = JSON.parse(execFileSync("python3", ["-c", py], { encoding: "utf8" }));
  assert.deepEqual(out, ["5+ (against ranged attacks only)", "4+ (against melee attacks only)", "6+ (4+ against Psychic Attacks)", "4+", "2+*", "5+ (against ranged attacks only)", null]);
});
