#!/usr/bin/env python3
"""
Merge data/mfm.json (PRIMARY, legal source) with data/grimslate.json (stratagems, detachment rule text,
enhancement text, unit keywords for battlefield roles) into the compact app/data/points.json
plus app/data/version.json.

points.json schema (compact keys):
{ v, fetched_at, mfm_version, gs_fetched_at, hash,
  battle_sizes: [{id, name, points, dp, enh, unit_limit, single3dp?}],
  rules_text: [...MFM 'Muster Armies' lines...],
  groups: [{name, factions:[{id, name, data}]}],          # Create-List picker tree (data = faction id holding points)
  factions: [{ id, name, url,
     units: [{ n: name, r: role, lg?: 1 (Legends), kw: [keywords], sg?: source group,
               t: [[from_unit, to_unit|null, [[models|null, points, label?], ...]], ...],   # cost tiers
               w?: [[wargear, points_per_item]], ch?: "up"|"down"|"mixed", ldr?: [...], sup?: [...], upd?: [...] }],
     dets: [{ n, dp, src: "mfm"|"gs", fd: [force dispositions], rs?: [restrictions], sup?: [...], chg?: [...],
              rule?: [name, text], enh: [[name, points, text|null, isUpgrade(0/1)]],
              st: [[name, cp, phase, type, turn, text]] }] }] }
"""
import argparse, datetime as dt, hashlib, json, os, re, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwapp_override  # noqa: E402  newest rules text (Warhammer 40,000 app detachments), applied last
import wahapedia_options  # noqa: E402  wargear options the secondary loadout data misses (Wahapedia export)
import gwapp_datasheets  # noqa: E402  Warhammer 40,000 app datasheets for chapter units the codex does not cover
import errata  # noqa: E402  official Update Log errata not yet in any app export (overrides/errata.json), applied very last
import curated  # noqa: E402  curated datasheets + two-source corrections (overrides/curated_datasheets.json), applied last
import codex_override  # noqa: E402  committed codex override layer (Space Marines 11th-ed codex)

MULTI_LEADER = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "multi_leader.json")))
BSDATA_WARGEAR = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "bsdata_wargear.json")))
# option limits that scale with unit size where GrimSlate only gives the 6-model maximum
# ("For every 3 models in this unit, this unit can have 1 Plasmacyte." - GW app / 40k.app / BSData)
OPTION_MAS = {("Skorpekh Destroyers", "Plasmacyte"): [[3, 1], [6, 2]], ("Ophydian Destroyers", "Plasmacyte"): [[3, 1], [6, 2]]}
OPTION_MAS_CI = {(k[0].lower(), k[1].lower()): v for k, v in OPTION_MAS.items()}
# Datasheet lines "Any number of models can each be equipped with 1 <item>" and
# "Any number of models can each be equipped with one of the following: 1 A / 1 B"
# (Wahapedia wh40k11ed, same text on the Warhammer 40,000 app). The secondary composition
# stores max 1 on the option, and the app reads a numeric max as a cap for the whole unit.
# Each model may take one. Options that already share a slot still total at most the model count,
# so clearing that unit cap is the whole fix. "1 model can be equipped with ..." is a real unit cap
# and is not listed here (Anchorite Sarcophagus, Homing beacon, Helix Gauntlet).
PER_MODEL_GEAR = {
    "Canoptek Wraiths": ("Particle caster", "Transdimensional beamer"),
    "Canoptek Spyders": ("Two particle beamers", "Fabricator claw array", "Gloom prism"),
    "Armoured Sentinels": ("Sentinel chainsaw", "Hunter-killer missile"),
    "Scout Sentinels": ("Sentinel chainsaw", "Hunter-killer missile"),
    "Cronos": ("Spirit Vortex",),
    "Carnifexes": ("Bio-plasma", "Spine banks"),
    "Ripper Swarms": ("Spinemaw",),
    "Kapricus Defenders": ("Smoke launcher",),
    "Veteran Bike Squad": ("Long Vigil melee weapon",),
}
BSDATA_LEADERS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "bsdata_leaders.json")))
for _f, _v in BSDATA_LEADERS.get("xl", {}).items():
    for _n, _x in _v.items():
        MULTI_LEADER.setdefault("leaders", {}).setdefault(_f, {}).setdefault(_n, _x)
CHAOS_ASTARTES = {"chaos-space-marines", "death-guard", "world-eaters", "emperors-children", "thousand-sons"}
CSM_MARK_UNITS = {"Heretic Astartes Daemon Prince", "Heretic Astartes Daemon Prince with wings"}
MARK_NAMES = {"Khorne", "Nurgle", "Slaanesh", "Tzeentch", "Chaos Undivided"}


def strip_dp_marks(ds_out, stats):
    """The secondary rules data attaches the Heretic Astartes Daemon Prince's Mark of Chaos wargear abilities
    (Khorne: +2 S hellforged weapons, Tzeentch: +3 A infernal cannon, ...) to every CSM character / vehicle and to their
    allied copies. Only the two Daemon Princes have that wargear choice: drop those cards everywhere else."""
    dp = (ds_out.get("chaos-space-marines") or {}).get("units") or {}
    texts = {(a[0], a[1], a[2]) for n in CSM_MARK_UNITS for a in ((dp.get(n) or {}).get("wa") or []) if a[0] in MARK_NAMES}
    if not texts: return
    for fid, f in ds_out.items():
        for n, d in (f.get("units") or {}).items():
            if n in CSM_MARK_UNITS or not d or not d.get("wa"): continue
            keep = [a for a in d["wa"] if (a[0], a[1], a[2]) not in texts]
            if len(keep) != len(d["wa"]):
                d["wa"] = keep; stats["dp_mark_cards_removed"] = stats.get("dp_mark_cards_removed", 0) + 1
DP_MARK_SLOT = "Mark of Chaos"   # the app's loadout key ('<model>|Mark of Chaos'): saved lists keep their pick
DP_MARK_GODS = ("Khorne", "Nurgle", "Slaanesh", "Tzeentch")
_DP_MARK_SLOT_RE = re.compile(r"^(?:daemonic\s+)?allegiance$|^marks?\s+of\s+chaos$", re.I)


def normalize_dp_mark_slot(lo, stats):
    """Heretic Astartes Daemon Prince (with and without wings): the datasheet's 'Daemonic Allegiance' choice (GW app /
    Wahapedia 11e: must select KHORNE, TZEENTCH, NURGLE or SLAANESH; each gives its characteristic modifier). The
    secondary source has shipped it as 'Mark of Chaos' (optional, + Chaos Undivided; until 2026-12-03) and as
    'Daemonic Allegiance' (one required, Khorne default; from 2026-12-04). Whatever the slot is called, publish it under
    one stable name so the app's mark logic and saved lists ('<model>|Mark of Chaos' picks) keep working, as exactly one
    required pick of the four gods (the datasheet rule); the option texts are kept as the source has them."""
    for m in (lo or {}).get("m") or []:
        for sl in m[4] or []:
            names = {o[0] for o in sl[1] or []}
            if not (_DP_MARK_SLOT_RE.match(sl[0] or "") or (names and names <= MARK_NAMES and len(names) >= 4)):
                continue
            if sl[0] != DP_MARK_SLOT:
                stats["dp_mark_slot_renamed"] = stats.get("dp_mark_slot_renamed", 0) + 1
                sl[0] = DP_MARK_SLOT
            # the rule: 'you must select one of' KHORNE / TZEENTCH / NURGLE / SLAANESH (no Chaos Undivided, not optional)
            gods = [o for o in sl[1] if o[0] in DP_MARK_GODS]
            if len(gods) == len(DP_MARK_GODS) and (len(gods) != len(sl[1]) or sl[3] != 1 or sl[5]):
                stats["dp_mark_slot_fixed"] = stats.get("dp_mark_slot_fixed", 0) + 1
                sl[1] = gods; sl[2] = [d for d in (sl[2] or []) if d in DP_MARK_GODS][:1] or [gods[0][0]]; sl[3] = 1; sl[5] = 0


NEW_CODEX_FACTIONS = {"adeptus-custodes"}   # MFM lists the full post-codex detachment list; secondary-only ones are obsolete
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))

SLUG_MAP = {"tau-empire": "t-au-empire", "emperors-children": "emperor-s-children",
            "imperial-agents": "agents-of-the-imperium"}

GROUPS = [
    ("Chaos", ["chaos-daemons", "chaos-knights", "chaos-space-marines", "chaos-titan-legions", "death-guard",
               "emperors-children", "thousand-sons", "world-eaters"]),
    ("Imperium", ["adepta-sororitas", "adeptus-custodes", "adeptus-mechanicus", "astra-militarum", "grey-knights",
                  "imperial-agents", "imperial-knights", "titan-legions"]),
    ("Imperium - Adeptus Astartes", ["black-templars", "blood-angels", "dark-angels", "deathwatch",
                                     "imperial-fists@space-marines", "iron-hands@space-marines",
                                     "raven-guard@space-marines", "salamanders@space-marines", "space-marines",
                                     "space-wolves", "ultramarines@space-marines", "white-scars@space-marines"]),
    ("Xenos", ["aeldari", "drukhari", "genestealer-cults", "leagues-of-votann", "necrons", "orks", "tau-empire",
               "tyranids"]),
]

ROLE_ORDER = ["Epic Hero", "Character", "Battleline", "Dedicated Transport", "Infantry", "Mounted", "Beast",
              "Swarm", "Monster", "Vehicle", "Fortification", "Other"]



_CTRL = __import__("re").compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
def strip_ctrl(o):
    """drop stray control characters (e.g. \x07 bullets from the GW app text) from every string, keeping \n and \t"""
    if isinstance(o, str): return _CTRL.sub("", o)
    if isinstance(o, list): return [strip_ctrl(x) for x in o]
    if isinstance(o, dict): return {k: strip_ctrl(v) for k, v in o.items()}
    return o

def norm(s):
    s = (s or "").lower().replace("’", "'").replace("‘", "'")
    s = re.sub(r"\[legends\]|\(legends\)", "", s)
    return re.sub(r"[^a-z0-9]", "", s)



_PREV = None


def prev_gs_dets(fid):
    """secondary-source-only detachments of `fid` in the last published app/data/points.json (read before rebuild)"""
    global _PREV
    if _PREV is None:
        try:
            _PREV = {f["id"]: [d for d in f.get("dets", []) if d.get("src") == "gs"]
                     for f in json.load(open(os.path.join(ROOT, "app", "data", "points.json"), encoding="utf-8"))["factions"]}
        except (OSError, ValueError, KeyError):
            _PREV = {}
    return _PREV.get(fid, [])


_PREV_NAMES = None


def pnorm(s):
    """name key for keeping published display names: case / dash / apostrophe variants only ('[Legends]' kept)"""
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("’", "'").replace("‘", "'"))


def prev_names(fid):
    """({pnorm: unit name}, {pnorm: detachment name}) of `fid` in the last published app/data/points.json"""
    global _PREV_NAMES
    if _PREV_NAMES is None:
        _PREV_NAMES = {}
        try:
            for f in json.load(open(os.path.join(ROOT, "app", "data", "points.json"), encoding="utf-8"))["factions"]:
                _PREV_NAMES[f["id"]] = ({pnorm(u["n"]): u["n"] for u in f.get("units", [])},
                                        {pnorm(d["n"]): d["n"] for d in f.get("dets", [])})
        except (OSError, ValueError, KeyError):
            pass
    return _PREV_NAMES.get(fid, ({}, {}))


def keep_published_names(items, prev, stats, what):
    """A source re-spelling a name (GrimSlate 17 Oct 2026: 'Caladius Annihilator Grav‑Tank' -> '... Grav-tank',
    'Grav‑Assault Force' -> 'Grav-Assault Force') must not rename it: saved lists reference units / detachments by
    display name. Same letters and digits as a published name -> keep the published spelling."""
    taken = {x["n"] for x in items}
    for x in items:
        p = prev.get(pnorm(x["n"]))
        if p and p != x["n"] and p not in taken:
            taken.discard(x["n"]); taken.add(p)
            x["n"] = p
            stats[f"{what}_names_kept_from_previous_build"] += 1


def title_name(s):
    """MFM names are upper case; GrimSlate has proper case. Fallback: smart title-case."""
    t = s.title()
    t = re.sub(r"'S\b", "'s", t).replace("’S", "’s")
    for w in ["Of", "The", "And", "In", "With", "On", "To", "A"]:
        t = re.sub(rf"(?<=\s){w}(?=\s)", w.lower(), t)
    return t


def role_from_keywords(kws, name, leader_of):
    k = {x.lower() for x in kws or []}
    if "epic hero" in k:
        return "Epic Hero"
    if "character" in k:
        return "Character"
    if "battleline" in k:
        return "Battleline"
    if "dedicated transport" in k:
        return "Dedicated Transport"
    if "fortification" in k:
        return "Fortification"
    for r in ["Vehicle", "Monster", "Mounted", "Beast", "Swarm", "Infantry"]:
        if r.lower() in k:
            return r
    if "aircraft" in k or "walker" in k or "titanic" in k:
        return "Vehicle"
    if leader_of:
        return "Character"
    if re.search(r"titan|tank|sicaran|grinder|vyper|atv|pylon|battery|hauler|walker|speeder|bike|knight", name, re.I):
        return "Vehicle"
    return "Other"


def compile_slot(sl, wnames):
    """[name, opts[[name, max, text, wIdx, maxAtSize]], defaults, minTotal, maxTotal, optional]"""
    opts = []
    for o in sl.get("options") or []:
        if not o.get("name"):
            continue
        keys = [norm(o["name"])] + [norm(g) for g in (o.get("grants") or [])]
        widx = next((i for i, wn in enumerate(wnames) if wn in keys), None)
        mas = [[m.get("unitSize"), m.get("max")] for m in (o.get("max_at_size") or []) if isinstance(m, dict)] or None
        opts.append([o["name"], o.get("max"), (o.get("text") or None), widx, mas])
    if not opts:
        return None
    return [sl.get("slot") or "Options", opts, sl.get("default") or [], sl.get("min_total"), sl.get("max_total"),
            1 if sl.get("optional") else 0]


def wcount(opt):
    """how many copies of its granted wargear one pick of a GrimSlate option gives (1 if unknown)."""
    gc = opt.get("grants_count")
    if isinstance(gc, int) and gc > 0:
        return gc
    m = re.match(r"^\s*(\d+)\s*(?:x\s+)?\S", str(opt.get("name") or ""), flags=re.I)
    return int(m.group(1)) if m and 1 < int(m.group(1)) <= 10 else 1


def compile_loadout(gu, wargear_costs):
    """GrimSlate composition/wargear options -> compact loadout model (points stay MFM-only)."""
    comp = (gu or {}).get("composition") or []
    if not comp:
        return None
    wnames = []
    for w in wargear_costs or []:
        wn = {norm(w["name"])}
        for gw in (gu.get("wargear_costs") or []):
            if norm(gw.get("item")) == norm(w["name"]):
                wn |= {norm(x) for x in gw.get("match_names") or []}
        wnames.append(wn)
    wflat = [w for w in wnames]

    def widx_slot(sl):
        res = compile_slot(sl, [])
        if not res:
            return None
        for o, src in zip(res[1], [x for x in sl.get("options") or [] if x.get("name")]):
            keys = {norm(src["name"])} | {norm(g) for g in (src.get("grants") or [])}
            o[3] = next((i for i, wn in enumerate(wflat) if wn & keys), None)
            # one pick can grant several of the MFM-priced item ("2 ectoplasma cannons" = 2 x "Per Ectoplasma cannon"):
            # GrimSlate's grants_count (else a leading "N " in the option name) multiplies the per-item cost
            if o[3] is not None and (wargear_costs[o[3]].get("per_item", True)):
                n = wcount(src)
                if n > 1:
                    o.append(n)
        return res

    models = []
    for c in comp:
        if not c.get("name"):
            continue
        mas = [[m.get("unitSize"), m.get("max")] for m in (c.get("max_at_size") or []) if isinstance(m, dict)] or None
        models.append([c["name"], c.get("min") or 0, c.get("max") if c.get("max") is not None else (c.get("min") or 1),
                       c.get("fixed") or [], [x for x in (widx_slot(sl) for sl in c.get("options") or []) if x],
                       c.get("upgrades_from"), mas, 1 if c.get("add_on") else 0])
    unit_slots = [x for x in (widx_slot(sl) for sl in gu.get("unit_wargear_options") or []) if x]
    mc = gu.get("model_constraints") or {}
    lo = {"m": models}
    if unit_slots:
        lo["u"] = unit_slots
    if mc.get("minModels") is not None:
        lo["mn"] = mc.get("minModels")
    if mc.get("maxModels") is not None:
        lo["mx"] = mc.get("maxModels")
    return lo


def loosen_per_model_gear(units, stats):
    """Drop unit-wide max 1 on gear the datasheet allows on every model (see PER_MODEL_GEAR)."""
    n = 0
    for u in units:
        names = PER_MODEL_GEAR.get(u.get("n"))
        lo = u.get("lo")
        if not names or not lo:
            continue
        want = {x.lower() for x in names}
        slots = [sl for m in lo.get("m") or [] for sl in m[4] or []] + list(lo.get("u") or [])
        for sl in slots:
            for o in sl[1]:
                if str(o[0]).strip().lower() in want and o[1] == 1 and not o[4]:
                    o[1] = None
                    n += 1
    if n:
        stats["per_model_gear_uncapped"] = stats.get("per_model_gear_uncapped", 0) + n


def gs_alt_keys(name):
    """Alternative GrimSlate lookup keys for an MFM unit name (spelling variants, never a different unit)."""
    base = re.sub(r"\s*\[legends\]\s*", " ", str(name), flags=re.I).strip()
    base = re.sub(r"(?i)defence", "defense", base)
    out = []
    for n in (base, re.sub(r"(?i)\s+with\s+.*$", "", base)):
        k = norm(n)
        out += [k, k[:-1] if k.endswith("s") else k + "s", norm(n + " battle tank"), norm(n + " [legends]")]
    return [k for i, k in enumerate(out) if k and k not in out[:i]]


INV_TEXT = [
    # datasheet invulnerable-save wording that is a sentence instead of a value -> short value + condition, the form the
    # Space Marines Judiciar already uses ("4+ (against melee attacks only)")
    (re.compile(r"^(?:This (?:model|unit)|Models in this unit) (?:has|have) an? (\d\+) invulnerable save against (ranged|melee) attacks\.?$", re.I),
     lambda m: f"{m.group(1)} (against {m.group(2).lower()} attacks only)"),
    (re.compile(r"^(?:This (?:model|unit)|Models in this unit) (?:has|have) an? (\d\+) invulnerable save\.\s*This invulnerable save is improved to (\d\+) against\s+Psychic Attacks\.?$", re.I),
     lambda m: f"{m.group(1)} ({m.group(2)} against Psychic Attacks)"),
]


def short_inv(v):
    if not isinstance(v, str):
        return v
    for rx, fn in INV_TEXT:
        m = rx.match(v.strip())
        if m:
            return fn(m)
    return v


def normalize_inv(datasheets, stats):
    """Every faction: invulnerable saves written as a full sentence -> short value (datasheets + extra stat rows)."""
    n = 0
    for f in ((datasheets or {}).get("factions") or datasheets or {}).values():
        if not isinstance(f, dict):
            continue
        for d in (f.get("units") or {}).values():
            if "inv" in d:
                nv = short_inv(d["inv"])
                if nv != d["inv"]:
                    d["inv"] = nv; n += 1
            for x in d.get("sx") or []:
                if len(x) > 2 and isinstance(x[2], str):
                    nv = short_inv(x[2])
                    if nv != x[2]:
                        x[2] = nv; n += 1
    stats["inv_text_shortened"] = stats.get("inv_text_shortened", 0) + n


def apply_titanicus_traitoris(factions, ds, stats):
    """Chaos Titan Legions use the Adeptus Titanicus datasheets with IMPERIUM -> CHAOS (Titanicus Traitoris)."""
    f = next((x for x in factions if x["id"] == "chaos-titan-legions"), None)
    if not f:
        return
    n = 0
    for u in f.get("units") or []:
        if u.get("af"):
            continue
        kw = list(u.get("kw") or [])
        swapped = ["Chaos" if str(k) == "Imperium" else k for k in kw]
        if "Chaos" not in swapped:
            swapped.append("Chaos")
        if swapped != kw:
            u["kw"] = swapped; n += 1
        if u.get("fk") == "Adeptus Titanicus":
            u["fk"] = "Titanicus Traitoris"
    fd = (ds or {}).get("chaos-titan-legions") or {}
    for name, d in (fd.get("units") or {}).items():
        if not str(name).startswith("Chaos"):
            continue
        for a in d.get("ab") or []:
            if len(a) > 1 and isinstance(a[1], str) and "friendly Imperium model" in a[1]:
                a[1] = a[1].replace("friendly Imperium model", "friendly Chaos model"); n += 1
        if d.get("kw"):
            d["kw"] = ["Chaos" if str(k) == "Imperium" else k for k in d["kw"]]
    stats["titanicus_traitoris_swaps"] = stats.get("titanicus_traitoris_swaps", 0) + n


def apply_allies(factions, ds, stats):
    """Allied units from faction rules (overrides/allies.json): copy the source faction's units in as a group with a points cap."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "allies.json")
    if not os.path.exists(p):
        return
    by = {f["id"]: f for f in factions}
    rules = []
    for r in json.load(open(p))["rules"]:   # "to" may list several factions (Assigned Agents, Freeblades, Dreadblades)
        for t in (r["to"] if isinstance(r["to"], list) else [r["to"]]):
            rules.append(dict(r, to=t))
    for r in rules:
        to = by.get(r["to"])
        if not to or r["to"] == r.get("from"):
            continue
        al = {"label": r["label"], "caps": r.get("caps"), "text": r["text"]}
        if r.get("uc"): al["uc"] = r["uc"]
        if r.get("req_kw"): al["rk"] = r["req_kw"]
        if r.get("no_warlord"): al["nw"] = 1
        if r.get("no_enh"): al["ne"] = 1
        if r.get("gr"): al["gr"] = r["gr"]   # Daemonic Pact: per-god non-BATTLELINE <= BATTLELINE
        if r.get("group"):   # an existing group of the faction (e.g. Legions of Excess): just add the cap
            for u in to["units"]:
                if u.get("grp") == r["group"]: u["ally"] = al
            continue
        src = by.get(r["from"]); have = {u["n"] for u in to["units"]}; n = 0
        for u in (src or {}).get("units", []):
            kw = set(u.get("kw") or [])
            ok = r.get("all") or u["n"] in r.get("units", []) or kw & set(r.get("kw_any", [])) or (u.get("fk") in r.get("fk_any", []))
            if not ok or u.get("af") or kw & set(r.get("kw_none", [])) or u["n"] in have or u.get("req") or (u.get("grp") and not (u.get("fk") in r.get("fk_any", []) or kw & set(r.get("kw_any", [])))):
                continue
            c = json.loads(json.dumps(u)); c["grp"] = r["label"]; c["ally"] = al; c["af"] = r["from"]
            if r.get("titans"): c["tn"] = 1   # Titanic Support: hidden until the list's Show Titans option is on
            if r.get("src_kw") and r["src_kw"] not in (c.get("kw") or []): c["kw"] = (c.get("kw") or []) + [r["src_kw"]]   # every Knight carries its allegiance keyword
            to["units"].append(c); n += 1
            if u["n"] in ds.get(r["from"], {}).get("units", {}):
                ds.setdefault(r["to"], {"rules": [], "units": {}})["units"][u["n"]] = ds[r["from"]]["units"][u["n"]]
        stats["allied_units_" + r["to"]] = stats.get("allied_units_" + r["to"], 0) + n


def merge(mfm, gs):
    gsf = {f["id"]: f for f in gs.get("factions", [])}
    # global indexes for fallbacks (e.g. Space Marines units on chapter pages)
    g_units, g_dets = {}, {}
    for f in gs.get("factions", []):
        for u in f["units"]:
            g_units.setdefault(norm(u["name"]), u)
        for d in f["detachments"]:
            cur = g_dets.get(norm(d["name"]))
            if cur is None or (not cur["stratagems"] and d["stratagems"]):
                g_dets[norm(d["name"])] = d
    stats = Counter()
    unmatched_dets, out_factions = [], []
    ds_out = merge.datasheets = {}
    merge.codex_report = {}
    merge.gwapp_report = {}
    merge.errata_report = []
    merge.gwapp_ds_report = {}
    sing = lambda n: n.replace("s", "")   # spelling variants: 'broodbrothersauxilia' ~ 'broodbrotherauxilia'
    for mf in mfm["factions"]:
        gf = gsf.get(SLUG_MAP.get(mf["id"], mf["id"]))
        fu = {}
        if gf:
            for u in gf["units"]:
                fu.setdefault(norm(u["name"]), u)
        units = []
        for u in mf["units"]:
            gu = fu.get(norm(u["name"])) or g_units.get(norm(u["name"]))
            fuzzy = None
            if not gu:
                # spelling variants only (plural/singular, Defence/Defense, "[Legends]", "... with <weapon>" suffix);
                # the unit keeps its MFM display name so saved lists never change
                for k in gs_alt_keys(u["name"]):
                    fuzzy = fu.get(k) or g_units.get(k)
                    if fuzzy:
                        stats["units_matched_fuzzy"] += 1
                        break
            stats["units"] += 1
            stats["units_with_keywords"] += bool(gu or fuzzy)
            name = (gu or {}).get("name") or title_name(u["name"])
            gu = gu or fuzzy
            kws = (gu or {}).get("keywords") or []
            name = re.sub(r"\s*\[Legends\]\s*$", "", name)
            cu = {"_gu": gu, "n": name, "r": role_from_keywords(kws, name, u.get("leader_of")), "kw": kws,
                  "t": [[t["from_unit"], t["to_unit"],
                         [[c["models"], c["points"]] + ([c["label"]] if c.get("label") else []) for c in t["costs"]]]
                        for t in u["cost_tiers"]]}
            if u.get("legends"):
                cu["lg"] = 1
            if u.get("source_group") and norm(u["source_group"]) != norm(mf["name"]):
                cu["sg"] = title_name(u["source_group"])
            if u.get("wargear_costs"):
                cu["w"] = [[w["name"], w["points"]] for w in u["wargear_costs"]]
            if u.get("points_change"):
                ups = any((c.get("change") or 0) > 0 for t in u["cost_tiers"] for c in t["costs"])
                downs = any((c.get("change") or 0) < 0 for t in u["cost_tiers"] for c in t["costs"])
                cu["ch"] = "mixed" if ups and downs else ("up" if ups else "down" if downs else
                                                           ("up" if u["points_change"] == "increased" else "down"))
            deltas = [[c.get("label") or (f"{c['models']} model" + ("s" if c["models"] != 1 else "") if c.get("models") else ""), c["change"]]
                      for c in (u["cost_tiers"][0]["costs"] if u["cost_tiers"] else []) if c.get("change")]
            if deltas:
                cu["chd"] = deltas
            lo = compile_loadout(gu, u.get("wargear_costs"))
            if lo:
                for sl in lo.get("u", []) + [s for m in lo["m"] for s in m[4]]:
                    for o in sl[1]:
                        # MFM unit names are upper-case ("SKORPEKH DESTROYERS"): match case-insensitively on the display name
                        mas = OPTION_MAS_CI.get((name.lower(), o[0].lower()))
                        if mas:
                            o[4] = json.loads(json.dumps(mas))
                cu["lo"] = lo
                stats["units_with_loadout"] += 1
                stats["loadout_options"] += sum(len(sl[1]) for m in lo["m"] for sl in m[4]) + sum(len(sl[1]) for sl in lo.get("u", []))
                stats["wargear_linked"] += len({o[3] for m in lo["m"] for sl in m[4] for o in sl[1] if o[3] is not None} |
                                               {o[3] for sl in lo.get("u", []) for o in sl[1] if o[3] is not None})
            stats["wargear_priced"] += len(u.get("wargear_costs") or [])
            if (gu or {}).get("faction_keyword"):
                cu["fk"] = gu["faction_keyword"]
            if u.get("unit_group"):
                cu["grp"] = title_name(u["unit_group"])
            if u.get("leader_of"):
                cu["ldr"] = u["leader_of"]
            if u.get("support_for"):
                cu["sup"] = u["support_for"]
            if u.get("changes"):
                cu["upd"] = u["changes"]
            units.append(cu)
        # display names must be unique per faction (lists reference units by name). Example: Space Wolves has a
        # current "Venerable Dreadnought" (130/140) and a Legends one (165) -> the Legends copy becomes "... [Legends]".
        seen_names = Counter(x["n"] for x in units)
        for x in units:
            if seen_names[x["n"]] > 1 and x.get("lg"):
                x["n"] = f'{x["n"]} [Legends]'
                stats["renamed_duplicate_units"] += 1
        seen_names = Counter()
        for x in units:
            seen_names[x["n"]] += 1
            if seen_names[x["n"]] > 1:
                x["n"] = f'{x["n"]} ({seen_names[x["n"]]})'
                stats["renamed_duplicate_units"] += 1
        prev_u, prev_d = prev_names(mf["id"])
        keep_published_names(units, prev_u, stats, "unit")
        units.sort(key=lambda x: (ROLE_ORDER.index(x["r"]) if x["r"] in ROLE_ORDER else 99, x["n"].lower()))

        gdets = {norm(d["name"]): d for d in (gf or {}).get("detachments", [])}
        dets, seen = [], set()
        for md in mf.get("detachments", []):
            stats["detachments"] += 1
            gd = gdets.get(norm(md["name"])) or g_dets.get(norm(md["name"]))
            if gd and not gd["stratagems"] and g_dets.get(norm(md["name"]), {}).get("stratagems"):
                gd = {**gd, "stratagems": g_dets[norm(md["name"])]["stratagems"]}
            ge = {norm(e["name"]): e for e in (gd or {}).get("enhancements", [])}
            if gd:
                stats["detachments_matched"] += 1
                stats["detachments_with_stratagems"] += bool(gd["stratagems"])
            else:
                unmatched_dets.append(f'{mf["id"]}: {md["name"]}')
            enh = []
            for e in md["enhancements"]:
                g = ge.get(norm(e["name"])) or ge.get(norm(re.sub(r"\(.*?\)", "", e["name"])))
                stats["enhancements"] += 1
                stats["enhancements_with_text"] += bool(g and g.get("text"))
                upg = 1 if "(upgrade)" in e["name"].lower() else 0   # MFM's own marker is authoritative
                enh.append([e["name"], e["points"], (g or {}).get("text"), upg]
                           + ([{"k": e["attach"]["kind"], "u": e["attach"]["units"]}] if e.get("attach") else []))
            cd = {"n": (gd or {}).get("name") or title_name(md["name"]), "dp": md["detachment_points"], "src": "mfm",
                  "fd": md.get("force_dispositions", []), "enh": enh,
                  "st": [[s["name"], s["cp"], s.get("phase"), s.get("type"), s.get("turn"), s.get("text")]
                         for s in (gd or {}).get("stratagems", [])]}
            if gd and gd.get("detachment_points") is not None and gd["detachment_points"] != md["detachment_points"]:
                stats["dp_disagreements"] += 1
                cd["gs_dp"] = gd["detachment_points"]
            for k_src, k_dst in (("restrictions", "rs"), ("support", "sup"), ("changes", "chg")):
                if md.get(k_src):
                    cd[k_dst] = md[k_src]
            if gd and gd.get("rule"):
                cd["rule"] = [gd["rule"].get("name"), gd["rule"].get("text")]
            dets.append(cd)
            seen.add(norm(md["name"]))
        # Detachments GrimSlate lists that the current MFM does not (e.g. Space Marine codex detachments
        # awaiting their codex). Included but flagged src="gs"; skipped when no DP (Boarding Actions etc.).
        # Factions covered by the codex override are the exception: the codex replaced their whole detachment
        # list and the MFM lists it in full, so GrimSlate-only ones there are obsolete (pre-codex) and dropped
        # (a codex detachment an MFM faction page happens to omit stays, flagged as not in the MFM).
        # factions whose new codex replaced the whole detachment list in the MFM (Custodes, Oct 2026) - same treatment
        drop_gs_only = codex_override.covers(mf["id"]) or mf["id"] in NEW_CODEX_FACTIONS
        for gd in (gf or {}).get("detachments", []):
            if norm(gd["name"]) in seen or gd.get("detachment_points") is None:
                continue
            # the same detachment under a spelling variant of its MFM name (GSC "Brood Brother(s) Auxilia")
            if any(sing(norm(gd["name"])) == sing(x) for x in seen):
                stats["gs_only_spelling_duplicates_dropped"] += 1
                continue
            if drop_gs_only and not codex_override.has_detachment(mf["id"], gd["name"]):
                stats["gs_only_detachments_dropped"] += 1
                continue
            stats["gs_only_detachments"] += 1
            cd = {"n": gd["name"], "dp": gd["detachment_points"], "src": "gs",
                  "fd": [gd["force_disposition"]] if gd.get("force_disposition") else [],
                  "enh": [[e["name"], e["points"], e.get("text"), 1 if e.get("is_upgrade") else 0]
                          for e in gd["enhancements"]],
                  "st": [[s["name"], s["cp"], s.get("phase"), s.get("type"), s.get("turn"), s.get("text")]
                         for s in gd["stratagems"]]}
            if drop_gs_only:
                # a codex detachment the MFM omits on this faction's page (Black Templars Gladius): enhancement
                # names/costs from the MFM's Space Marines page, never the secondary source's points
                sm = next((x for x in mfm["factions"] if x["id"] == "space-marines"), None)
                smd = next((x for x in (sm or {}).get("detachments", []) if norm(x["name"]) == norm(gd["name"])), None)
                if smd:
                    cd["enh"] = [[e["name"], e["points"], None, 1 if "(upgrade)" in e["name"].lower() else 0] for e in smd["enhancements"]]
                    cd["dp"] = smd["detachment_points"]
                    cd["fd"] = smd.get("force_dispositions", cd["fd"])
            if gd.get("unique_tag"):
                cd["rs"] = [f'UNIQUE: {gd["unique_tag"].upper()}']
            if gd.get("rule"):
                cd["rule"] = [gd["rule"].get("name"), gd["rule"].get("text")]
            dets.append(cd)
        if drop_gs_only and codex_override.covers(mf["id"]):
            # a codex detachment this faction's MFM page omits that the last published build had (Black Templars
            # Gladius) and the secondary source has since dropped (GrimSlate Oct 13/16 2026): kept while the Warhammer
            # 40,000 app still lists it for the faction, rebuilt from the MFM Space Marines page (names/points/DP);
            # codex_override.apply below fills rule, stratagems and enhancement text
            have = {norm(d["n"]) for d in dets}
            app_dets = gwapp_override.det_index(mf["id"])
            sm = next((x for x in mfm["factions"] if x["id"] == "space-marines"), None)
            for pd in prev_gs_dets(mf["id"]):
                smd = next((x for x in (sm or {}).get("detachments", []) if norm(x["name"]) == norm(pd["n"])), None)
                if (norm(pd["n"]) in have or not smd or smd.get("detachment_points") is None
                        or gwapp_override.key(pd["n"]) not in app_dets or not codex_override.has_detachment(mf["id"], pd["n"])):
                    continue
                stats["codex_detachments_kept_from_previous_build"] += 1
                dets.append({"n": pd["n"], "dp": smd["detachment_points"], "src": "gs",
                             "fd": smd.get("force_dispositions", pd.get("fd") or []),
                             "enh": [[e["name"], e["points"], None, 1 if "(upgrade)" in e["name"].lower() else 0]
                                     for e in smd["enhancements"]], "st": [],
                             **({"rs": pd["rs"]} if pd.get("rs") else {})})
        keep_published_names(dets, prev_d, stats, "detachment")
        dets.sort(key=lambda d: (d["src"] != "mfm", d["n"].lower()))
        apply_army_groups(mf["id"], units, stats)
        apply_detachment_restrictions(mf, units, dets, stats)
        # datasheets (profiles / abilities) ship in a separate file: unit display name -> compact datasheet
        frules = (gf or {}).get("faction_rules") or []
        frn = {norm(r.get("name")) for r in frules}
        f_ds = {}
        for x in units:
            gu = x.pop("_gu", None)
            cds = compact_ds(gu, frn) if gu else None
            if cds:
                f_ds[x["n"]] = cds
                stats["units_with_datasheet"] += 1
                stats["units_with_weapon_profiles"] += bool(cds["wp"])
                stats["units_with_abilities"] += bool(cds["ab"] or cds["cr"] or cds["fa"])
        f_rules = [[r.get("name"), r.get("text") or ""] for r in frules]
        # codex override layer: beats GrimSlate for datasheets / loadouts / detachment rules+stratagems+enhancement text
        codex_override.apply(mf["id"], units, dets, f_ds, f_rules,
                             {x["n"]: [{"name": w[0]} for w in x.get("w") or []] for x in units},
                             stats, merge.codex_report, role_from_keywords)
        gwapp_override.apply(mf["id"], dets, stats, merge.gwapp_report)
        gwapp_datasheets.apply(mf["id"], units, f_ds, stats, merge.gwapp_ds_report)
        if mf["id"] == "adeptus-custodes":   # rules target DREADNOUGHT; the app's keyword list omits it on the walkers
            for u in units:
                # GrimSlate 2026-10-17 tags every unit EMISSARIES: no such keyword in the GW app (v995) or the codex rules
                if "Emissaries" in (u.get("kw") or []):
                    u["kw"] = [k for k in u["kw"] if k != "Emissaries"]
                if u["n"].endswith("Dreadnought") and "Dreadnought" not in (u.get("kw") or []):
                    u["kw"] = (u.get("kw") or []) + ["Dreadnought"]
        wahapedia_options.apply(mf["id"], units, stats)
        curated.apply(mf["id"], units, f_ds, stats)
        curated.apply_rules(mf["id"], f_rules, stats, app=(json.load(open(gwapp_datasheets.PATH, encoding="utf-8")).get("factions") or {}).get(mf["id"]))
        merge.errata_report.extend(errata.apply(mf["id"], units, dets, f_ds, f_rules, stats))
        errata.apply_log(mf["id"], f_rules, stats)
        # Re-apply two-source datasheet/loadout fixes after errata: Blood Angels Chaplain with Jump Pack is aliased
        # from the generic Chaplain with Jump Pack when it still has no datasheet, and that copy must not restore
        # the generic Absolvor Bolt Pistol or any other curated correction.
        curated.apply_fixes(mf["id"], units, f_ds, stats)
        loosen_per_model_gear(units, stats)
        for u in units:   # roles of units whose keywords arrived late (GW-app-only datasheets) or that are still unsorted
            u.pop("_army_group", None)
            if u.pop("_rerole", None) or u.get("r") == "Other":
                r = role_from_keywords(u.get("kw"), u["n"], u.get("ldr"))
                if r != u.get("r"):
                    stats["roles_from_late_keywords"] = stats.get("roles_from_late_keywords", 0) + 1
                    u["r"] = r
        if mf["id"] == "chaos-space-marines":
            # Marks of Chaos are a wargear choice only on the two Daemon Princes (their datasheet); for everything else
            # the mark is a keyword chosen under the Pactbound Zealots rule (entry.mark in the app). Cultists: no boons.
            for x in units:
                lo = x.get("lo") or {}
                if x["n"] in CSM_MARK_UNITS: normalize_dp_mark_slot(lo, stats)
                for m in lo.get("m") or []:
                    keep = x["n"] in CSM_MARK_UNITS
                    m[4] = [sl for sl in m[4] if (sl[0] != "Mark of Chaos" or keep) and not (sl[0] == "Chaos Boons" and "Damned" in (x.get("kw") or []))]
                    stats["csm_slots_cleaned"] += 1
        if mf["id"] in CHAOS_ASTARTES:
            # Chaos Rhino: combi-bolter (swap to combi-weapon), optional additional combi-bolter, optional havoc launcher
            # (all five Heretic Astartes datasheets). Chaos Land Raider: optional combi-bolter/combi-weapon + havoc.
            pre = "Inferno c" if mf["id"] == "thousand-sons" else "C"
            cb, cw = pre + "ombi-bolter", pre + "ombi-weapon"
            for x in units:
                for m in (x.get("lo") or {}).get("m") or []:
                    if x["n"] == "Chaos Rhino":
                        m[4] = [["Pintle weapon", [[cb, 1, None, None, None], [cw, 1, None, None, None]], [cb], 1, None, 0],
                                [cb, [[cb, 1, None, None, None]], [], 0, None, 1],
                                ["Havoc launcher", [["Havoc launcher", 1, None, None, None]], [], 0, None, 1]]
                        stats["chaos_transport_slots"] = stats.get("chaos_transport_slots", 0) + 1
                    elif x["n"] == "Chaos Land Raider":
                        for sl in m[4]:
                            if sl[0] == "Pintle weapon":
                                sl[2], sl[3], sl[5] = [], 0, 1
                        stats["chaos_transport_slots"] = stats.get("chaos_transport_slots", 0) + 1
        for x in units:   # New Recruit (BSData) parity: extra Leader targets confirmed by the datasheet text
            extra = BSDATA_LEADERS.get("ldr", {}).get(mf["id"], {}).get(x["n"])
            if extra:
                have = {t.upper() for t in x.get("ldr") or []}
                x["ldr"] = (x.get("ldr") or []) + [t.upper() for t in extra if t.upper() not in have]
                stats["bsdata_leader_targets"] = stats.get("bsdata_leader_targets", 0) + 1
        for x in units:   # retinue units that join another unit (Loyal Protector, Attachés, Servitor Retinue...)
            j = BSDATA_LEADERS.get("join", {}).get(mf["id"], {}).get(x["n"])
            if j:
                x["jn"] = j["jn"]; x["jg"] = j["jg"]
                if j.get("jl"): x["jl"] = j["jl"]
                if j.get("must"): x["jm"] = 1
                stats["bsdata_join_units"] = stats.get("bsdata_join_units", 0) + 1
        for x in units:
            for w in BSDATA_WARGEAR.get("fixed", {}).get(mf["id"], {}).get(x["n"], []):
                m = ((x.get("lo") or {}).get("m") or [None])[0]
                if m is not None and w.lower() not in [y.lower() for y in m[3]]:
                    m[3].append(w); stats["bsdata_wargear_added"] = stats.get("bsdata_wargear_added", 0) + 1
        ml = MULTI_LEADER
        for x in units:
            if x["n"] in ml.get("leaders", {}).get(mf["id"], {}):
                x["xl"] = ml["leaders"][mf["id"]][x["n"]]
            if x["n"] in ml.get("bodies", {}).get(mf["id"], {}):
                x["ml"] = ml["bodies"][mf["id"]][x["n"]]
        for x in units:
            unique_slot_names(x.get("lo"))
        units.sort(key=lambda x: (ROLE_ORDER.index(x["r"]) if x["r"] in ROLE_ORDER else 99, x["n"].lower()))
        ds_out[mf["id"]] = {"rules": f_rules, "units": f_ds}
        out_factions.append({"id": mf["id"], "name": mf["name"], "url": mf["url"], "units": units, "dets": dets})
    strip_dp_marks(ds_out, stats)
    return out_factions, stats, unmatched_dets


def unique_slot_names(lo):
    """Selections are stored per "<model>|<slot name>", so two slots with the same name on one model (Black Templars
    Gladiator Valiant: two fixed "Multi-melta" slots) would share one key. Later duplicates become "Name (2)"."""
    if not lo:
        return
    for slots in [m[4] for m in lo.get("m") or []] + [lo.get("u") or []]:
        seen = Counter()
        for sl in slots:
            seen[sl[0]] += 1
            if seen[sl[0]] > 1:
                sl[0] = f"{sl[0]} ({seen[sl[0]]})"


def compact_ds(gu, frn):
    """GrimSlate datasheet -> compact form: s stats, inv invuln, ab [[name,text]], wa wargear abilities
    [[option,name,text]], cr core rule names, fa faction ability names, wp weapons [[name, r|m, [[profile, range, A,
    BS/WS, S, AP, D, [keywords]]]]], ml model loadouts [[model, [weapon names]]], tr transport text."""
    ds = gu.get("datasheet") or {}
    if not ds or not (ds.get("stats") or ds.get("weapons") or ds.get("abilities")):
        return None
    ab = ds.get("abilities") or []
    is_inv = lambda a: norm(a.get("name")) in ("invulnerablesave", "invulnerable")
    inv = next((a.get("text") for a in ab if is_inv(a)), None)
    rules = [r for r in ds.get("rules") or [] if r]
    wid = ds.get("weapon_ids") or {}
    out = {"s": ds.get("stats"),
           "ab": [[a.get("name"), a.get("text") or ""] for a in ab if not is_inv(a)],
           "wa": [[w.get("option"), w.get("name"), w.get("text") or ""] for w in ds.get("wargear_abilities") or []],
           "cr": [r for r in rules if norm(r) not in frn],
           "fa": [r for r in rules if norm(r) in frn],
           "wp": [[w.get("name"), "r" if w.get("type") == "ranged" else "m",
                   [[p.get("profile"), p.get("range"), p.get("a"), p.get("skill"), p.get("s"), p.get("ap"), p.get("d"), p.get("keywords") or []]
                    for p in w.get("profiles") or []]] for w in ds.get("weapons") or []],
           "ml": [[m.get("name"), [wid.get(i, i) for i in m.get("weapons") or []]] for m in ds.get("model_loadouts") or []]}
    if inv:
        out["inv"] = inv
    if ds.get("transport"):
        out["tr"] = ds["transport"]
    return out


ARMY_GROUPS = os.path.join(HERE, "overrides", "army_groups.json")


def apply_army_groups(fid, units, stats):
    """Units an army rule lets into the army without the army's faction keyword (overrides/army_groups.json, e.g.
    Adeptus Custodes ANATHEMA PSYKANA): their own faction keyword + group (so 'ADEPTUS CUSTODES model only'
    enhancements and ADEPTUS CUSTODES stratagem targets exclude them), never detachment-locked, and Characters can
    be the Warlord only with the detachments named (u["wr"])."""
    try:
        groups = json.load(open(ARMY_GROUPS, encoding="utf-8"))["factions"].get(fid) or []
    except (OSError, ValueError, KeyError):
        return
    for g in groups:
        for u in units:
            if norm(g["keyword"]) not in {norm(k) for k in u.get("kw") or []}:
                continue
            u["fk"] = g["faction_keyword"]; u["grp"] = g["group"]; u["_army_group"] = 1
            u.pop("req", None)
            if g.get("warlord_detachments") and "character" in {k.lower() for k in u.get("kw") or []}:
                u["wr"] = list(g["warlord_detachments"])
            stats["army_group_units"] += 1


def apply_detachment_restrictions(mf, units, dets, stats):
    """Units that can only be taken with particular detachments -> unit["req"] = [detachment names].
    Neither MFM nor GrimSlate has an explicit field, so this is derived from both (conservatively):
      1. MFM lists the unit in a named sub-group of the faction page that is not an MFM faction
         (e.g. World Eaters "BLOOD LEGIONS", Death Guard "PLAGUE LEGIONS"),
      2. the unit is not part of the army faction: it has a GrimSlate faction keyword that differs from the army's and it
         has neither the army's faction keyword nor the faction name among its keywords
         (Harlequins / Ynnari carry AELDARI, Ultramarines characters carry ADEPTUS ASTARTES -> not restricted),
      3. the group's name appears in the rule text of some (not all) of the faction's detachments
         (BLOOD LEGIONS -> Khorne Daemonkin). Those detachments unlock the unit."""
    main_fk = Counter(u.get("fk") for u in units if u.get("fk") and not u.get("grp")).most_common(1)
    main_fk = main_fk[0][0] if main_fk else None
    ident = {norm(mf["name"])} | ({norm(main_fk)} if main_fk else set())
    groups = {}
    for u in units:
        if u.get("grp"):
            groups.setdefault(u["grp"], []).append(u)
    for g, us in groups.items():
        if norm(g) in ident:
            continue
        outsiders = [u for u in us if u.get("fk") and norm(u["fk"]) not in ident and not ({norm(k) for k in u.get("kw") or []} & ident)
                     and not u.get("_army_group")]
        if not outsiders:
            continue
        pat = re.compile(r"\b" + re.escape(g).replace(r"\ ", r"\s+") + r"\b", re.I)
        unlock = [d["n"] for d in dets if d.get("rule") and pat.search(f"{d['rule'][0]} {d['rule'][1]}")]
        if not unlock or len(unlock) == len(dets):
            continue
        for u in outsiders:
            u["req"] = unlock
            stats["detachment_restricted_units"] += 1
        stats["restricted_groups"] += 1
        print(f"  restricted: {mf['id']}: {g} ({len(outsiders)} units) -> only with {', '.join(unlock)}", file=sys.stderr)


def load_core_strats():
    """Core Stratagems (11th-ed Core Rules s.15): fresh data/core_stratagems.json from scraper/fetch_core_strats.py when it
    looks right, else the transcribed copy in scraper/overrides/core_stratagems.json. -> {src, st: [[NAME, CP, phase,
    "Core Stratagem", turn, text]]}"""
    for p in (os.path.join(ROOT, "data", "core_stratagems.json"), os.path.join(HERE, "overrides", "core_stratagems.json")):
        try:
            d = json.load(open(p, encoding="utf-8"))
            st = d.get("stratagems") or []
            if len(st) >= 8 and all("TARGET:" in x[5] for x in st):
                return {"src": d.get("source"), "st": st}
        except Exception:  # noqa: BLE001
            continue
    return {"src": None, "st": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mfm", default=os.path.join(ROOT, "data", "mfm.json"))
    ap.add_argument("--gs", default=os.path.join(ROOT, "data", "grimslate.json"))
    ap.add_argument("--outdir", default=os.path.join(ROOT, "app", "data"))
    a = ap.parse_args()
    mfm = json.load(open(a.mfm, encoding="utf-8"))
    try:
        gs = json.load(open(a.gs, encoding="utf-8"))
    except Exception as e:
        print(f"warning: GrimSlate data unavailable ({e}); building MFM-only", file=sys.stderr)
        gs = {"factions": []}
    factions, stats, unmatched = merge(mfm, gs)
    apply_titanicus_traitoris(factions, merge.datasheets, stats)
    apply_allies(factions, merge.datasheets, stats)
    normalize_inv(merge.datasheets, stats)
    ids = {f["id"]: f["name"] for f in factions}
    # faction artwork downloaded by fetch_images.py (optional)
    img_index = {}
    ip = os.path.join(ROOT, "app", "assets", "factions", "index.json")
    if os.path.exists(ip):
        img_index = json.load(open(ip))
    for f in factions:
        im = img_index.get(f["id"])
        if im:
            f["img"] = f"assets/factions/{im['thumb']}"
            f["banner"] = f"assets/factions/{im['banner']}"
    stats["factions_with_images"] = sum(1 for f in factions if f.get("img"))
    fimg = {f["id"]: f.get("img") for f in factions}
    groups = []
    for gname, members in GROUPS:
        items = []
        for m in members:
            sub, _, data = m.partition("@")
            data = data or sub
            if data in ids:
                items.append({"id": sub, "name": ids.get(sub) or title_name(sub.replace("-", " ")), "data": data,
                              **({"img": fimg[data]} if fimg.get(data) else {})})
        groups.append({"name": gname, "factions": items})
    listed = {i["data"] for g in groups for i in g["factions"]}
    extra = [{"id": f, "name": n, "data": f} for f, n in ids.items() if f not in listed]
    if extra:
        groups.append({"name": "Other", "factions": extra})

    sizes = []
    for b in (mfm.get("muster") or {}).get("battle_sizes", []):
        sizes.append({"id": norm(b["name"]), "name": b["name"], "points": b["points"],
                      "dp": b["detachment_points"], "enh": b["enhancement_limit"], "unit_limit": b["unit_limit"],
                      **({"single3dp": True} if b["name"].lower() == "incursion" else {})})
    if not sizes:  # fallback to the values published in the MFM v1.5 'Muster Armies' table
        sizes = [{"id": "incursion", "name": "Incursion", "points": 1000, "dp": 2, "enh": 2, "unit_limit": 2,
                  "single3dp": True},
                 {"id": "strikeforce", "name": "Strike Force", "points": 2000, "dp": 3, "enh": 4, "unit_limit": 3}]
    if not any(s["points"] == 3000 for s in sizes):
        # Not defined by the current MFM: points only, no DP/enhancement/unit limits enforced.
        sizes.append({"id": "onslaught", "name": "Onslaught", "points": 3000, "dp": None, "enh": None,
                      "unit_limit": None, "undefined_limits": True})

    # held factions: keep the previously published data (points + datasheets) until the hold is lifted
    hold = (json.load(open(os.path.join(HERE, "overrides", "hold.json"))).get("factions") or {}) if os.path.exists(os.path.join(HERE, "overrides", "hold.json")) else {}
    if hold:
        try:
            prev_p = json.load(open(os.path.join(a.outdir, "points.json")))
            prev_d = json.load(open(os.path.join(a.outdir, "datasheets.json")))
        except Exception:  # noqa: BLE001
            prev_p = prev_d = None
        for fid, h in hold.items():
            old = next((f for f in (prev_p or {}).get("factions", []) if f["id"] == fid), None)
            if not old:
                print(f"warn: hold {fid}: no previously published data - publishing the new build", file=sys.stderr); continue
            old = {**old, "held": h.get("held_at") or old.get("held") or True}
            factions[:] = [old if f["id"] == fid else f for f in factions]
            if fid in (prev_d or {}).get("factions", {}):
                merge.datasheets[fid] = prev_d["factions"][fid]
            print(f"  hold: {fid} kept at previously published data ({old['held']})", file=sys.stderr)

    body = strip_ctrl( {"battle_sizes": sizes, "rules_text": (mfm.get("muster") or {}).get("rules_text", []),
            "groups": groups, "factions": factions})
    content = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    h = hashlib.sha256(content.encode()).hexdigest()[:16]
    meta = {"v": 1, "fetched_at": mfm.get("fetched_at"), "mfm_version": mfm.get("source_version"),
            "gs_fetched_at": gs.get("fetched_at"), "hash": h,
            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    points = {**meta, **body}
    os.makedirs(a.outdir, exist_ok=True)
    pj = os.path.join(a.outdir, "points.json")
    with open(pj + ".tmp", "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(pj + ".tmp", pj)
    nunits = sum(len(f["units"]) for f in factions)
    version = {**meta, "factions": len(factions), "units": nunits}
    # Meta win rates (listhammer) ship as a separate file so a stats refresh never changes the points hash.
    # source: fresh scrape in data/ (not committed), else the copy already published in app/data (fail-safe fallback)
    wr_src = os.path.join(ROOT, "data", "winrates.json")
    wr_pub = os.path.join(ROOT, "app", "data", "winrates.json")
    if not os.path.exists(wr_src):
        wr_src = wr_pub
    elif os.path.exists(wr_pub):  # never let an older cached scrape replace newer published stats
        try:
            fa = json.load(open(wr_src, encoding="utf-8")).get("fetched_at") or ""
            fb = json.load(open(wr_pub, encoding="utf-8")).get("fetched_at") or ""
            if fb > fa:
                print(f"note: published winrates ({fb}) newer than data/winrates.json ({fa}) - keeping published", file=sys.stderr)
                wr_src = wr_pub
        except Exception:  # noqa: BLE001
            pass
    if os.path.exists(wr_src):
        try:
            wr = json.load(open(wr_src, encoding="utf-8"))
            wr.pop("elapsed_s", None)
            # recent tournament lists (full list text) are big: one lazily-loaded file per faction in meta-lists/
            rl = wr.pop("recent_lists", None)
            if rl:
                ld = os.path.join(a.outdir, "meta-lists")
                os.makedirs(ld, exist_ok=True)
                for slug, v in rl.items():
                    if not re.fullmatch(r"[a-z0-9-]+", slug or ""):
                        continue
                    lc = json.dumps({"fetched_at": wr.get("fetched_at"), **v}, ensure_ascii=False, separators=(",", ":"))
                    with open(os.path.join(ld, slug + ".json.tmp"), "w", encoding="utf-8") as f:
                        f.write(lc)
                    os.replace(os.path.join(ld, slug + ".json.tmp"), os.path.join(ld, slug + ".json"))
                wr["lists_hash"] = hashlib.sha256(json.dumps(rl, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
                wr["lists_available"] = sorted(k for k, v in rl.items() if (v.get("std") or {}).get("lists") or (v.get("rtt") or {}).get("lists"))
                print(f"meta-lists/: {len(rl)} faction files", file=sys.stderr)
            wc = json.dumps(wr, ensure_ascii=False, separators=(",", ":"))
            wj = os.path.join(a.outdir, "winrates.json")
            with open(wj + ".tmp", "w", encoding="utf-8") as f:
                f.write(wc)
            os.replace(wj + ".tmp", wj)
            version["winrates_fetched_at"] = wr.get("fetched_at")
            version["winrates_range"] = (wr.get("date_range") or {}).get("dates")
            # hash the content only (not fetched_at) so an unchanged daily re-fetch doesn't count as new data
            wh = {k: v for k, v in wr.items() if k != "fetched_at"}
            version["winrates_hash"] = hashlib.sha256(json.dumps(wh, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
            print(f"winrates.json: {len(wc)/1024:.0f} KB, {len(wr.get('factions', []))} factions", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print("warn: winrates not bundled:", e, file=sys.stderr)
    # weapon profiles missing from the secondary source (overrides/weapon_profiles.json, 2-source verified)
    _wpo = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "weapon_profiles.json")))["units"]
    _wpo_only = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "weapon_profiles.json"))).get("only", {})
    for _fid, _fd in merge.datasheets.items():
        for _n, _u in (_fd.get("units") or {}).items():
            if _n in _wpo_only and _fid not in _wpo_only[_n]:
                continue
            for _w in _wpo.get(_n, []):
                if not any(norm(x[0]) == norm(_w[0]) for x in _u.get("wp") or []):
                    _u.setdefault("wp", []).append(json.loads(json.dumps(_w))); stats["weapon_profiles_added"] = stats.get("weapon_profiles_added", 0) + 1
    # Cultist Mob: the secondary source still carried 10th-ed Chaos Boons as wargear abilities; the 11th-ed datasheet
    # (GW app / Wahapedia) has only autopistol / bolt pistol (Champion) / brutal assault weapon and no boons
    for _fd in merge.datasheets.values():
        for _n, _u in (_fd.get("units") or {}).items():
            if _n in ("Cultist Mob", "Cultist Mob with Firearms") and _u.get("wa"):
                _u["wa"] = []; stats["cultist_boons_removed"] = stats.get("cultist_boons_removed", 0) + 1
    # datasheets (GrimSlate profiles/abilities) - separate file so rules-text changes never touch the points hash
    dsb = {"source": "Secondary rules data (profiles, abilities, keywords); Codex: Space Marines 11th ed. override (scraper/overrides)", "gs_fetched_at": gs.get("fetched_at"),
           "data_version": gs.get("data_version"), "data_hash": gs.get("data_hash"), "game_system": gs.get("game_system"),
           "weapon_keywords": gs.get("weapon_keywords") or {}, "core_st": load_core_strats(), "factions": merge.datasheets}
    dsb = strip_ctrl(dsb)
    # every datasheet carries the list fields the app iterates (a missing "wa" made the stats view throw)
    for _f in dsb["factions"].values():
        for _u in (_f.get("units") or {}).values():
            for _k in ("ab", "wa", "cr", "fa", "wp", "ml"):
                if not isinstance(_u.get(_k), list): _u[_k] = []
    # hash the content only (not the fetch time) so an unchanged GrimSlate isn't republished every day
    dsc = json.dumps({k: v for k, v in dsb.items() if k != "gs_fetched_at"}, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    dsh = hashlib.sha256(dsc.encode()).hexdigest()[:16]
    dsj = os.path.join(a.outdir, "datasheets.json")
    with open(dsj + ".tmp", "w", encoding="utf-8") as f:
        f.write(json.dumps({"hash": dsh, **dsb}, ensure_ascii=False, separators=(",", ":")))
    os.replace(dsj + ".tmp", dsj)
    version["datasheets_hash"] = dsh
    version["datasheets_version"] = gs.get("data_version")
    print(f"datasheets.json: {os.path.getsize(dsj)/1024:.0f} KB, hash {dsh}", file=sys.stderr)
    vj = os.path.join(a.outdir, "version.json")
    with open(vj + ".tmp", "w", encoding="utf-8") as f:
        json.dump(version, f, ensure_ascii=False, indent=1)
    os.replace(vj + ".tmp", vj)
    s = stats
    print(f"points.json: {os.path.getsize(pj)/1024:.0f} KB, hash {h}, {len(factions)} factions, {nunits} units", file=sys.stderr)
    print(f"  units with GrimSlate keywords/roles: {s['units_with_keywords']}/{s['units']}", file=sys.stderr)
    print(f"  MFM detachments matched to GrimSlate: {s['detachments_matched']}/{s['detachments']} "
          f"(with stratagems: {s['detachments_with_stratagems']}); DP disagreements: {s['dp_disagreements']}", file=sys.stderr)
    print(f"  enhancements with rules text: {s['enhancements_with_text']}/{s['enhancements']}", file=sys.stderr)
    print(f"  GrimSlate-only detachments added (flagged): {s['gs_only_detachments']}", file=sys.stderr)
    print(f"  datasheets: {s['units_with_datasheet']}/{s['units']} units, weapon profiles {s['units_with_weapon_profiles']}, "
          f"abilities {s['units_with_abilities']}", file=sys.stderr)
    print(f"  units with loadout data (GrimSlate composition): {s['units_with_loadout']}/{s['units']}, "
          f"{s['loadout_options']} options; MFM priced wargear linked to options: {s['wargear_linked']}/{s['wargear_priced']}", file=sys.stderr)
    print(f"  duplicate unit names disambiguated: {s['renamed_duplicate_units']}", file=sys.stderr)
    print(f"  factions with artwork: {s['factions_with_images']}/{len(factions)}", file=sys.stderr)
    print(f"  codex override: {s['codex_datasheets']} datasheets, {s['codex_detachments']} detachments, "
          f"{s['codex_stratagems']} stratagems, {s['codex_enhancements']} enhancement texts", file=sys.stderr)
    json.dump(merge.codex_report, open(os.path.join(ROOT, "data", "codex_report.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(merge.gwapp_ds_report, open(os.path.join(ROOT, "data", "gwapp_ds_report.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(merge.gwapp_report, open(os.path.join(ROOT, "data", "gwapp_report.json"), "w"), indent=1, ensure_ascii=False)
    if merge.errata_report:   # an errata entry that no longer matches anything (renamed upstream) - visible in the CI log
        print("errata not applied:\n  " + "\n  ".join(merge.errata_report), file=sys.stderr)
    stats_path = os.path.join(ROOT, "data", "build_stats.json")
    json.dump({"stats": dict(s), "unmatched_mfm_detachments": unmatched}, open(stats_path, "w"), indent=1)


if __name__ == "__main__":
    main()
