"""Idempotency check for the official errata layer (scraper/errata.py): re-applying every overrides/errata.json entry
to the PUBLISHED data (app/data, which already carries them - just like a future Warhammer 40,000 app export that has
caught up with the Update Log) must change nothing and report nothing as missing.
Prints a JSON summary; exit 1 when anything would be applied twice or no longer matches."""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import errata  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
D = json.load(open(os.path.join(ROOT, "app", "data", "datasheets.json"), encoding="utf-8"))["factions"]
P = json.load(open(os.path.join(ROOT, "app", "data", "points.json"), encoding="utf-8"))["factions"]
out = {"applied": [], "missed": [], "already": 0, "factions": 0}
for f in P:
    fid = f["id"]
    if fid not in D or not list(errata._entries(fid)):
        continue
    units, dets = copy.deepcopy(f["units"]), copy.deepcopy(f["dets"])
    f_ds, f_rules = copy.deepcopy(D[fid]["units"]), copy.deepcopy(D[fid]["rules"])
    before = json.dumps([units, dets, f_ds, f_rules], sort_keys=True)
    stats, rep = {}, []
    orig = errata._bump

    def bump(stats_, rep_, what, ok, where):
        if ok == "applied":
            out["applied"].append(f"{where}: {what}")
        return orig(stats_, rep_, what, ok, where)
    errata._bump = bump
    try:
        errata.apply(fid, units, dets, f_ds, f_rules, stats, rep)
    finally:
        errata._bump = orig
    out["missed"] += rep
    out["already"] += stats.get("errata_already", 0)
    out["factions"] += 1
    if json.dumps([units, dets, f_ds, f_rules], sort_keys=True) != before and not out["applied"]:
        out["applied"].append(f"{fid}: data changed")
print(json.dumps(out, indent=1, ensure_ascii=False))
sys.exit(1 if out["applied"] or out["missed"] else 0)
