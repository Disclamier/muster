"""Official errata layer (scraper/overrides/errata.json), applied LAST by build_data.py (after GrimSlate, the codex
override, the Warhammer 40,000 app layer and the curated layer).

Why: GW publishes balance-update errata on the rules site Update Log (https://40k-rules.warhammer-community.com/en/update-log)
days before the Warhammer 40,000 app / 40k.app / Wahapedia carry it. Every entry quotes the Update Log text.

Each entry is keyed by an Update Log version ("v1.7"). An entry is skipped automatically once a newer app export already
carries the change: an 'enh'/'st' rename is skipped when the new name is already present, text edits are idempotent.

Per faction (fid):
  army_rules_add  [[name, text]]                    append an army rule (skipped if a rule of that name exists)
  fa_add          {ability: [unit, ...]}            add a faction ability to those units' datasheets
  ab              {unit: {ability: {"n": new name, "t": text} | {"find": regex, "t": repl}}}  datasheet ability edits
  ab_add          {unit: [[name, text]]}
  ds_alias        {unit: source unit}               give a unit with no datasheet the datasheet/keywords/loadout of another
  dets            {detachment: {"rule": {"t"| "find"+"t"}, "st": {name: {...}}, "enh": {name: {...}}}}
                  st edit keys: n (new name), cp, phase, turn, t (full WHEN/TARGET/EFFECT text), find+t (regex replace)
                  enh edit keys: n, t, find+t
"""
import json, os, re

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "errata.json")
_cache = None


def load():
    global _cache
    if _cache is None:
        _cache = json.load(open(PATH, encoding="utf-8")) if os.path.exists(PATH) else {"versions": {}}
    return _cache


def _k(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("’", "'"))


def _edit(text, e):
    if "find" in e:
        new, n = re.subn(e["find"], lambda m: e["t"], text or "", count=1, flags=re.S)
        return new, n > 0
    return e["t"], True


def _bump(stats, rep, what, ok, where):
    stats["errata_applied" if ok else "errata_missed"] = stats.get("errata_applied" if ok else "errata_missed", 0) + 1
    if not ok:
        rep.append(f"{where}: {what} not found")


def apply(fid, units, dets, f_ds, f_rules, stats, report=None):
    rep = report if report is not None else []
    for ver, facs in sorted((load().get("versions") or {}).items()):
        E = facs.get(fid)
        if not E:
            continue
        where = f"{ver} {fid}"
        U = {u["n"]: u for u in units}
        for n, src in (E.get("ds_alias") or {}).items():
            u, s = U.get(n), U.get(src)
            if u and s and not f_ds.get(n) and f_ds.get(src):
                f_ds[n] = json.loads(json.dumps(f_ds[src]))
                for k in ("kw", "lo", "fk"):
                    if not u.get(k) and s.get(k):
                        u[k] = json.loads(json.dumps(s[k]))
                _bump(stats, rep, n, True, where)
            elif not (u and f_ds.get(n)):
                _bump(stats, rep, f"alias {n} <- {src}", False, where)
        for name, text in E.get("army_rules_add") or []:
            if not any(_k(r[0]) == _k(name) for r in f_rules):
                f_rules.append([name, text])
            _bump(stats, rep, name, True, where)
        for ab, names in (E.get("fa_add") or {}).items():
            for n in names:
                d = f_ds.get(n)
                if d is None:
                    _bump(stats, rep, f"{n} (faction ability {ab})", False, where); continue
                if ab not in (d.get("fa") or []):
                    d["fa"] = (d.get("fa") or []) + [ab]
                _bump(stats, rep, n, True, where)
        for name, e in (E.get("rules") or {}).items():
            r = next((r for r in f_rules if _k(r[0]) == _k(name)), None)
            ok = False
            if r is not None:
                r[1], ok = _edit(r[1], e)
            _bump(stats, rep, f"army rule {name} (have: {[x[0] for x in f_rules]})", ok, where)
        ab_items = []
        for n, edits in (E.get("ab") or {}).items():
            if n == "*":   # every datasheet of the faction that has the ability
                for ab, e in edits.items():
                    hits = [m for m, d in f_ds.items() if any(_k(re.sub(r"\(aura\)", "", a[ni], flags=re.I)) == _k(ab) for key, ni in (("ab", 0), ("wa", 1)) for a in d.get(key) or [])]
                    if not hits:
                        _bump(stats, rep, f"*/{ab}", False, where)
                    ab_items += [(m, {ab: e}) for m in hits]
            else:
                ab_items.append((n, edits))
        for n, edits in ab_items:
            d = f_ds.get(n)
            for ab, e in edits.items():
                hit, ni = None, 0
                for key, ni in (("ab", 0), ("wa", 1)):   # ab [name, text]; wa [option, name, text]
                    for a in (d or {}).get(key) or []:
                        if _k(re.sub(r"\(aura\)", "", a[ni], flags=re.I)) == _k(re.sub(r"\(aura\)", "", ab, flags=re.I)) or ("n" in e and _k(a[ni]) == _k(e["n"])):
                            hit = a; break
                    if hit: break
                ok = False
                if hit is not None:
                    if "n" in e: hit[ni] = e["n"]
                    hit[ni + 1], ok = _edit(hit[ni + 1], e)
                _bump(stats, rep, f"{n}/{ab}", ok, where)
        for n, adds in (E.get("ab_add") or {}).items():
            d = f_ds.get(n)
            if d is None:
                _bump(stats, rep, f"{n} ab_add", False, where); continue
            for a in adds:
                if not any(_k(x[0]) == _k(a[0]) for x in d.setdefault("ab", [])):
                    d["ab"].append(list(a))
                _bump(stats, rep, f"{n}/{a[0]}", True, where)
        D = {_k(d["n"]): d for d in dets}
        for dn, de in (E.get("dets") or {}).items():
            d = D.get(_k(dn))
            if d is None:
                _bump(stats, rep, f"detachment {dn}", False, where); continue
            if "rule" in de:
                r = de["rule"]
                if "n" in r: d["rule"][0] = r["n"]
                d["rule"][1], ok = _edit(d["rule"][1], r)
                _bump(stats, rep, f"{dn} rule", ok, where)
            for sn, e in (de.get("st") or {}).items():
                s = next((x for x in d["st"] if _k(x[0]) in (_k(sn), _k(e.get("n")))), None)
                ok = False
                if s is not None:
                    if "n" in e: s[0] = e["n"]
                    if "cp" in e: s[1] = e["cp"]
                    if "phase" in e: s[2] = e["phase"]
                    if "turn" in e: s[4] = e["turn"]
                    s[5], ok = _edit(s[5], e) if "t" in e else (s[5], True)
                _bump(stats, rep, f"{dn}/{sn}", ok, where)
            for en, e in (de.get("enh") or {}).items():
                x = next((x for x in d["enh"] if _k(x[0]) in (_k(en), _k(e.get("n")))), None)
                ok = False
                if x is not None:
                    if "n" in e: x[0] = e["n"]
                    x[2], ok = _edit(x[2], e) if "t" in e else (x[2], True)
                _bump(stats, rep, f"{dn}/{en}", ok, where)
    return rep


# ---------------------------------------------------------------- Update Log card (every faction's official changes)
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "update_log.json")
SM_CHAPTERS = ["space-marines", "black-templars", "blood-angels", "dark-angels", "deathwatch", "space-wolves"]
# Update Log faction headings -> Muster faction ids (a chapter also gets the Adeptus Astartes codex entries)
LOG_GROUPS = {
    "Adepta Sororitas": ["adepta-sororitas"], "Adeptus Astartes": SM_CHAPTERS, "Adeptus Custodes": ["adeptus-custodes"],
    "Adeptus Mechanicus": ["adeptus-mechanicus"], "Adeptus Titanicus": ["titan-legions"], "Agents of the Imperium": ["imperial-agents"],
    "Astra Militarum": ["astra-militarum"], "Asuryani": ["aeldari"], "Black Templars": ["black-templars"], "Blood Angels": ["blood-angels"],
    "Chaos Knights": ["chaos-knights"], "Dark Angels": ["dark-angels"], "Death Guard": ["death-guard"], "Deathwatch": ["deathwatch"],
    "Drukhari": ["drukhari"], "Emperor's Children": ["emperors-children"], "Genestealer Cults": ["genestealer-cults"],
    "Grey Knights": ["grey-knights"], "Heretic Astartes": ["chaos-space-marines"], "Imperial Knights": ["imperial-knights"],
    "Iron Hands": ["space-marines"], "Leagues of Votann": ["leagues-of-votann"], "Legiones Daemonica": ["chaos-daemons"],
    "Necrons": ["necrons"], "Orks": ["orks"], "Raven Guard": ["space-marines"], "Space Wolves": ["space-wolves"],
    "T'au Empire": ["tau-empire"], "Thousand Sons": ["thousand-sons"], "Titanicus Traitoris": ["chaos-titan-legions"],
    "Tyranids": ["tyranids"], "Ultramarines": ["space-marines"], "World Eaters": ["world-eaters"],
}
_log = None


def _load_log():
    global _log
    if _log is None:
        try:
            _log = json.load(open(LOG_PATH, encoding="utf-8"))
        except Exception:
            _log = {}
    return _log


def _md(h):
    """Update Log body HTML (b/i/br) -> the rules-text markup Muster renders (**bold**, newlines)."""
    t = re.sub(r"<b>(\s*)(.*?)(\s*)</b>", r"\1<b>\2</b>\3", h or "", flags=re.S)
    t = re.sub(r"<br\s*/?>", "\n", t)
    t = re.sub(r"</?b>", "**", t)
    t = re.sub(r"</?i>", "", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&#x27;", "'")
    t = re.sub(r"\*\*(\s*)\*\*", r"\1", t)
    t = re.sub(r"\n\s*\n(?=■)", "\n", t)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", t)).strip()


def log_card(fid):
    """[name, text] army-rules card with this faction's errata + FAQs from the newest Update Log, or None."""
    U = _load_log()
    items = [i for i in U.get("items") or [] if fid in LOG_GROUPS.get((i.get("group") or "").replace("’", "'"), [])]
    if not items:
        return None
    parts = [f"Official changes from the Warhammer 40,000 rules site Update Log ({U.get('source', '')}). "
             "Points are already applied; the rules text in this list builder may lag until the Warhammer 40,000 app update."]
    for kind in ("Errata", "FAQs"):
        xs = [i for i in items if i.get("kind") == kind]
        if not xs:
            continue
        parts.append(f"**{kind.upper()}**")
        for i in xs:
            src = f" ({i['pub']})" if i.get("pub") and len(LOG_GROUPS.get((i.get('group') or '').replace('’', "'"), [])) > 1 else ""
            if kind == "FAQs":
                parts.append(f"**Q: {re.sub(r'^Q:\\s*', '', i.get('title') or '')}**\nA: {_md(i.get('html'))}")
            else:
                parts.append(f"**{i.get('title')}**{src}\n{_md(i.get('html'))}")
    return [f"Update Log {U.get('latest', '')} ({U.get('date', '')})", "\n\n".join(parts)]


def apply_log(fid, f_rules, stats):
    card = log_card(fid)
    if not card:
        return
    f_rules[:] = [r for r in f_rules if not str(r[0]).startswith("Update Log ")] + [card]
    stats["update_log_cards"] = stats.get("update_log_cards", 0) + 1
