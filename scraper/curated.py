"""Curated datasheet layer (scraper/overrides/curated_datasheets.json), applied last by build_data.py:
- factions.<fid>.<unit>: full datasheet for units no source covers (only fills a unit that still has none; 'kw' fills empty unit keywords; 'fkw' fills an empty unit faction keyword)
- fixes.<fid|*>.<unit>: corrections confirmed by two sources ('s'/'sx' stat patch, 'replace' whole datasheet, 'lo' loadout model, 'wp' weapon profile patch, 'ml'/'comp' datasheet loadout text, 'wa_add'/'ab_add' missing ability cards)"""
import json, os, re

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "curated_datasheets.json")
def load(): return json.load(open(PATH, encoding="utf-8"))

PF = {"r": 1, "a": 2, "bs": 3, "s": 4, "ap": 5, "d": 6}


def _k(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("’", "'"))


def _apply_wp(d, patches):
    """Patch datasheet weapons. Each spec may rename ('n'), replace profiles ('set'), edit profile fields ('prof'),
    or add a missing weapon ('add' = full [name, r|m, profiles] row). Lookup accepts the old or new name so the
    patch stays idempotent after a daily rebuild."""
    weapons = d.setdefault("wp", [])
    for wname, spec in (patches or {}).items():
        if not isinstance(spec, dict):
            continue
        w = next((x for x in weapons if _k(x[0]) in (_k(wname), _k(spec.get("n")))), None)
        if w is None:
            if spec.get("add"):
                weapons.append(json.loads(json.dumps(spec["add"])))
            continue
        if "n" in spec:
            w[0] = spec["n"]
        if "set" in spec:
            w[2] = json.loads(json.dumps(spec["set"]))
        for pn, pe in (spec.get("prof") or {}).items():
            profs = [p for p in w[2] if pn == "*" or _k(p[0]) == _k(pn) or (pn == "" and p[0] is None)]
            for p in profs:
                for f, i in PF.items():
                    if f in pe:
                        p[i] = pe[f]
                kws = p[7] if len(p) > 7 and p[7] is not None else []
                if "kw" in pe:
                    kws = list(pe["kw"])
                for kw in pe.get("kw_add") or []:
                    if not any(_k(x) == _k(kw) for x in kws):
                        kws.append(kw)
                rm = {_k(x) for x in pe.get("kw_rm") or []}
                kws = [x for x in kws if _k(x) not in rm]
                while len(p) < 8:
                    p.append(None)
                p[7] = kws


def apply_fixes(fid, units, f_ds, stats=None, C=None):
    """Two-source corrections only (no fill-missing-datasheet). Re-run after errata so a ds_alias copy cannot undo them."""
    C = C or load(); stats = stats if stats is not None else {}
    fx = C.get("fixes") or {}
    for scope in (fid, "*"):
        for n, p in (fx.get(scope) or {}).items():
            if not isinstance(p, dict): continue
            u = next((x for x in units if x["n"] == n), None)
            if not u: continue
            if "replace" in p: f_ds[n] = json.loads(json.dumps(p["replace"]))
            d = f_ds.get(n)
            if d is not None:
                if "s" in p: d["s"] = {**(d.get("s") or {}), **p["s"]}
                if "sx" in p: d["sx"] = json.loads(json.dumps(p["sx"]))
                if "wp" in p: _apply_wp(d, p["wp"])
                if "ml" in p: d["ml"] = json.loads(json.dumps(p["ml"]))
                if "comp" in p: d["comp"] = json.loads(json.dumps(p["comp"]))
                for a in p.get("wa_add") or []:
                    if not any(x[0] == a[0] for x in d.setdefault("wa", [])): d["wa"].append(a)
                for a in p.get("ab_add") or []:
                    if not any(x[0] == a[0] for x in d.setdefault("ab", [])): d["ab"].append(a)
            if "lo" in p: u["lo"] = json.loads(json.dumps(p["lo"]))
            stats["curated_fixes"] = stats.get("curated_fixes", 0) + 1


def apply(fid, units, f_ds, stats=None, C=None):
    """comp must be a list of lines (the stats view maps it)"""
    C = C or load(); stats = stats if stats is not None else {}
    for n, rec in (C["factions"].get(fid) or {}).items():
        u = next((x for x in units if x["n"] == n), None)
        if not u: continue
        if not f_ds.get(n):
            f_ds[n] = json.loads(json.dumps({k: v for k, v in rec.items() if k not in ("kw", "r")})); stats["curated_datasheets"] = stats.get("curated_datasheets", 0) + 1
        if not u.get("kw") and rec.get("kw"): u["kw"] = [n] + rec["kw"]
        if rec.get("fkw") and not u.get("fk"): u["fk"] = rec["fkw"][0]
        if rec.get("r") and u.get("r") in (None, "", "Other"): u["r"] = rec["r"]
    apply_fixes(fid, units, f_ds, stats, C)


def _ver(v):
    try: return int(str(v).split(".")[0])
    except (TypeError, ValueError): return 0


def apply_rules(fid, f_rules, stats=None, C=None, app=None):
    """rules.<fid>: curated army rules (codex print, checked against a second source). They beat older text from the other
    layers; only a newer Warhammer 40,000 app export (app['version'] above the curated 'app_version') that carries a rule
    of the same name wins over the curated text, so a later app update is not masked by this file.
    Entries are [name, text, meta]; meta may hold 'fl' (flavour), 'ka' (ka'tah abilities [name, when, target, effect]),
    'grants' (abilities the rule gives its units, e.g. an aura) and 'army' (army-construction rule)."""
    C = C or load(); stats = stats if stats is not None else {}
    rec = (C.get("rules") or {}).get(fid)
    if not rec: return f_rules
    from gwapp_datasheets import norm
    app = app or {}
    app_rules = {norm(r[0]): r for r in (app.get("rules") or [])} if _ver(app.get("version")) > _ver(rec.get("app_version")) else {}
    for r in rec.get("set") or []:
        newer = app_rules.get(norm(r[0]))
        new = json.loads(json.dumps(newer or r))
        i = next((j for j, x in enumerate(f_rules) if norm(x[0]) == norm(r[0])), None)
        if i is None: f_rules.append(new)
        else: f_rules[i] = new
        k = "gwapp_rules_newer" if newer else "curated_rules"
        stats[k] = stats.get(k, 0) + 1
    return f_rules
