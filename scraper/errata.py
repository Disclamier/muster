"""Official errata layer (scraper/overrides/errata.json), applied LAST by build_data.py (after GrimSlate, the codex
override, the Warhammer 40,000 app layer and the curated layer).

Why: GW publishes balance-update errata on the rules site Update Log (https://40k-rules.warhammer-community.com/en/update-log)
days before the Warhammer 40,000 app / 40k.app / Wahapedia carry it. Every entry quotes the Update Log text.

Idempotent by design: every operation either sets a value, or checks whether the source already carries the new text
(alphanumeric comparison) before editing - so when a newer app export already has an erratum it is counted as
"already" instead of being applied twice, and a text edit that matches nothing AND whose new text is absent is reported
in the build log ("errata not applied").

Entries are keyed by Update Log version ("v1.7"), then by faction id or a group name from GROUPS ("astartes" = every
Space Marine chapter faction). Per faction:
  army_rules_add  [[name, text]]                    append an army rule (skipped if a rule of that name exists)
  rules           {rule: edit}                      army-rule text edits
  fa_add          {ability: [unit, ...]}            add a faction ability to those units' datasheets
  ab              {unit|"*": {ability: edit | {"n": new name, ...} | {"rm": true}}}  datasheet ability edits
                  ("*" = every datasheet of the faction that has the ability; wargear abilities (wa) included)
  ab_add          {unit: [[name, text]]}
  ab_sub          {unit|"*": [[regex, repl], ...]}  regex substitution over every ability / wargear ability text
  kw              {unit: {"add": [..], "rm": [..]}} unit keywords (points list + datasheet)
  cr              {unit: {"add": [..], "rm": [..]}} core abilities
  inv             {unit: "4+"}                      invulnerable save
  tr              {unit: edit}                      transport capacity text
  lo_m            {unit: {model: [min, max]}}       unit composition (model counts)
  wp              {unit|"*": {weapon: {"prof": {profile|"*": {r,a,bs,s,ap,d,kw,kw_add,kw_rm}}, "set": [profiles], "n": new name}}}
                  profile = [name|null, range, A, BS/WS, S, AP, D, [keywords]]
  ds_alias        {unit: source unit}               give a unit with no datasheet the datasheet/keywords/loadout of another
  dets            {detachment: {"rule": edit, "st": {name: edit}, "enh": {name: edit}}}
                  st edit keys: n (new name), cp, phase, turn, when/target/effect (one section), t (full text), find+t
edit = {"t": full text} | {"find": regex, "t": replacement} | {"add": text appended} | {"pre": text prepended}
       | {"sub": [[regex, repl]]}   (regex spaces/apostrophes also match no-break spaces / curly quotes)
"""
import copy, json, os, re

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "overrides", "errata.json")
SM_CHAPTERS = ["space-marines", "black-templars", "blood-angels", "dark-angels", "deathwatch", "space-wolves"]
GROUPS = {"astartes": SM_CHAPTERS,   # Adeptus Astartes codex errata reach every chapter
          "astartes-dw-support": [c for c in SM_CHAPTERS if c != "deathwatch"]}   # chapters with the Deathwatch Support detachment
_cache = None


def load():
    global _cache
    if _cache is None:
        _cache = json.load(open(PATH, encoding="utf-8")) if os.path.exists(PATH) else {"versions": {}}
    return _cache


def _k(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("’", "'"))


def _has(text, new):
    return bool(_k(new)) and _k(new) in _k(text)


SECTIONS = ("WHEN", "TARGET", "EFFECT", "RESTRICTIONS")


def _rx(pat):
    """Update Log patterns are written with plain spaces/apostrophes; the app text has no-break spaces and curly quotes."""
    return pat.replace(" ", r"\s+").replace("'", "['’]")


def _lit(pat):
    return _k(re.sub(r"\\[sSdDwWbB]|\[[^\]]*\]|[\\^$.*+?(){}|]", "", pat))


def _edit(text, e):
    """-> (new text, status): status 'applied', 'already' (source already has it) or False (nothing matched)."""
    text = text or ""
    if "sub" in e:
        new, hit = text, 0
        for pat, rep in e["sub"]:
            new, n = re.subn(_rx(pat), rep, new, flags=re.S)
            hit += n
        if hit:
            return new, ("applied" if new != text else "already")
        # nothing matched: fine when the source already carries the result (replacement present / removed text absent)
        done = all((_has(text, rep) if rep else not (len(_lit(pat)) > 15 and _lit(pat) in _k(text))) for pat, rep in e["sub"])
        return text, ("already" if done else False)
    if "add" in e or "pre" in e:
        new_part = e.get("add") or e.get("pre")
        if _has(text, new_part):
            return text, "already"
        if "pre" in e:
            return (new_part + "\n\n" + text).strip(), "applied"
        return (text.rstrip() + "\n\n" + new_part).strip(), "applied"
    for sec in SECTIONS:
        key = sec.lower()
        if key in e:
            m = re.search(rf"(?:^|\n){sec}:[ \t]*(.*?)(?=\n(?:WHEN|TARGET|EFFECT|RESTRICTIONS?)\b|$)", text, flags=re.S)
            if not m:
                return text, False
            if _k(m.group(1)) == _k(e[key]):
                return text, "already"
            return text[:m.start(1)] + e[key] + text[m.end(1):], "applied"
    if "find" in e:
        m = re.search(_rx(e["find"]), text, flags=re.S)
        if m:   # the app export already carries part of the replacement outside the matched span: do not stack a second copy
            rest = _k(text[:m.start()] + text[m.end():])
            if any(len(_k(ln)) > 25 and _k(ln) in rest for ln in e["t"].split("\n")):
                return text, "already"
        new, n = re.subn(_rx(e["find"]), lambda m: e["t"], text, count=1, flags=re.S)
        if n:
            return new, ("already" if _k(new) == _k(text) else "applied")
        return text, ("already" if _has(text, e["t"]) else False)
    if "t" in e:
        return e["t"], ("already" if _k(text) == _k(e["t"]) else "applied")
    return text, "already"


def _bump(stats, rep, what, ok, where):
    key = {"applied": "errata_applied", "already": "errata_already", True: "errata_applied"}.get(ok, "errata_missed")
    stats[key] = stats.get(key, 0) + 1
    by = stats.setdefault("errata_by_faction", {})
    w = where.split(" ", 1)[-1]
    by[w] = by.get(w, 0) + (1 if ok else 0)
    if not ok:
        rep.append(f"{where}: {what} not found")


def _abname(s):
    return _k(re.sub(r"\(aura\)", "", s or "", flags=re.I))


PF = {"r": 1, "a": 2, "bs": 3, "s": 4, "ap": 5, "d": 6}


def _wp_apply(w, spec):
    """Edit one datasheet weapon [name, r|m, [profiles]] -> status."""
    before = json.dumps(w[2]) + "|" + w[0]
    if "n" in spec:
        w[0] = spec["n"]                              # weapon renamed
    if "set" in spec:
        w[2] = json.loads(json.dumps(spec["set"]))
    for pn, pe in (spec.get("prof") or {}).items():
        profs = [p for p in w[2] if pn == "*" or _k(p[0]) == _k(pn) or (pn == "" and p[0] is None)]
        if not profs:
            return False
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
    return "applied" if json.dumps(w[2]) + "|" + w[0] != before else "already"


def _entries(fid):
    for ver, facs in sorted((load().get("versions") or {}).items()):
        for key, E in facs.items():
            if key == fid or fid in GROUPS.get(key, []):
                yield ver, key, E


def apply(fid, units, dets, f_ds, f_rules, stats, report=None):
    rep = report if report is not None else []
    copied = set()

    def NAME(n, pool):   # unit names as the Update Log writes them ("Red Corsairs Reave-Captain") vs the data's casing
        if n in pool:
            return n
        return next((m for m in pool if _k(m) == _k(n)), n)

    def DS(n):   # copy-on-write: allied factions share datasheet objects; an erratum must not leak into another faction
        n = NAME(n, f_ds)
        d = f_ds.get(n)
        if d is not None and n not in copied:
            d = f_ds[n] = copy.deepcopy(d)
            copied.add(n)
        return d

    def UNIT(n):
        for i, u in enumerate(units):
            if _k(u["n"]) == _k(n):
                if ("u", n) not in copied:
                    units[i] = copy.deepcopy(u)
                    copied.add(("u", n))
                return units[i]
        return None

    for ver, key, E in _entries(fid):
        where = f"{ver} {fid}"
        U = {u["n"]: u for u in units}
        for n, src in (E.get("ds_alias") or {}).items():
            u, s = U.get(n), U.get(src)
            if u and s and not f_ds.get(n) and f_ds.get(src):
                f_ds[n] = copy.deepcopy(f_ds[src])
                copied.add(n)
                u = UNIT(n)
                for k in ("kw", "lo", "fk"):
                    if not u.get(k) and s.get(k):
                        u[k] = copy.deepcopy(s[k])
                _bump(stats, rep, n, "applied", where)
            elif u and f_ds.get(n):
                _bump(stats, rep, n, "already", where)
            else:
                _bump(stats, rep, f"alias {n} <- {src}", False, where)
        for name, text in E.get("army_rules_add") or []:
            r = next((r for r in f_rules if _k(r[0]) == _k(name)), None)
            if r is None:
                f_rules.append([name, text])
                _bump(stats, rep, name, "applied", where)
            else:
                st_ = "already" if _k(r[1]) == _k(text) else "applied"
                r[1] = text
                _bump(stats, rep, name, st_, where)
        for name, e in (E.get("rules") or {}).items():
            r = next((r for r in f_rules if _k(r[0]) == _k(name)), None)
            ok = False
            if r is not None:
                r[1], ok = _edit(r[1], e)
            _bump(stats, rep, f"army rule {name} (have: {[x[0] for x in f_rules]})", ok, where)
        for ab, names in (E.get("fa_add") or {}).items():
            for n in names:
                d = DS(n)
                if d is None:
                    _bump(stats, rep, f"{n} (faction ability {ab})", False, where); continue
                if ab not in (d.get("fa") or []):
                    d["fa"] = (d.get("fa") or []) + [ab]
                    _bump(stats, rep, n, "applied", where)
                else:
                    _bump(stats, rep, n, "already", where)
        # ---- datasheet abilities
        ab_items = []
        for n, edits in (E.get("ab") or {}).items():
            if n == "*":   # every datasheet of the faction that has the ability
                for ab, e in edits.items():
                    hits = [m for m, d in f_ds.items() if any(_abname(a[ni]) in (_abname(ab), _k(e.get("n"))) for key_, ni in (("ab", 0), ("wa", 1)) for a in d.get(key_) or [])]
                    if not hits:
                        _bump(stats, rep, f"*/{ab}", False, where)
                    ab_items += [(m, {ab: e}) for m in hits]
            else:
                ab_items.append((n, edits))
        for n, edits in ab_items:
            d = DS(n)
            for ab, e in edits.items():
                hit, ni, key_ = None, 0, None
                for key_, ni in (("ab", 0), ("wa", 1)):   # ab [name, text]; wa [option, name, text]
                    for a in (d or {}).get(key_) or []:
                        if _abname(a[ni]) == _abname(ab) or ("n" in e and _k(a[ni]) == _k(e["n"])):
                            hit = a; break
                    if hit: break
                ok = False
                if e.get("rm"):
                    if d is not None:
                        ok = "already" if hit is None else "applied"
                        if hit is not None:
                            d[key_] = [a for a in d[key_] if a is not hit]
                elif hit is not None:
                    renamed = "n" in e and hit[ni] != e["n"]
                    if "n" in e: hit[ni] = e["n"]
                    hit[ni + 1], ok = _edit(hit[ni + 1], e)
                    if renamed and ok: ok = "applied"
                _bump(stats, rep, f"{n}/{ab}", ok, where)
        for n, adds in (E.get("ab_add") or {}).items():
            d = DS(n)
            if d is None:
                _bump(stats, rep, f"{n} ab_add", False, where); continue
            for a in adds:
                x = next((x for x in d.setdefault("ab", []) if _abname(x[0]) == _abname(a[0])), None)
                if x is None:
                    d["ab"].append(list(a)); _bump(stats, rep, f"{n}/{a[0]}", "applied", where)
                else:
                    st_ = "already" if _k(x[1]) == _k(a[1]) else "applied"
                    x[1] = a[1]; _bump(stats, rep, f"{n}/{a[0]}", st_, where)
        for n, subs in (E.get("ab_sub") or {}).items():
            names = [m for m, d in f_ds.items() if any(re.search(p, a[-1], flags=re.S) for p, _ in subs for k_ in ("ab", "wa") for a in d.get(k_) or [])] if n == "*" else [n]
            if not names:
                _bump(stats, rep, f"*/sub {subs}", "already" if n == "*" else False, where)
            for m in names:
                d = DS(m)
                if d is None:
                    _bump(stats, rep, f"{m} ab_sub", False, where); continue
                res = []
                for k_ in ("ab", "wa"):
                    for a in d.get(k_) or []:
                        a[-1], ok = _edit(a[-1], {"sub": subs})
                        res.append(ok)
                _bump(stats, rep, f"{m} ab_sub", "applied" if "applied" in res else ("already" if res else False), where)
        # ---- keywords, core abilities, invulnerable save, composition
        for n, e in (E.get("kw") or {}).items():
            u, d = UNIT(n), DS(n)
            if u is None:
                _bump(stats, rep, f"{n} keywords", False, where); continue
            before = json.dumps([u.get("kw"), (d or {}).get("kw")])
            for obj in [u] + ([d] if d is not None and d.get("kw") else []):
                kws = obj.get("kw") or []
                for kw in e.get("add") or []:
                    if not any(_k(x) == _k(kw) for x in kws):
                        kws.append(kw)
                rm = {_k(x) for x in e.get("rm") or []}
                obj["kw"] = [x for x in kws if _k(x) not in rm]
            _bump(stats, rep, f"{n} keywords", "applied" if json.dumps([u.get("kw"), (d or {}).get("kw")]) != before else "already", where)
        for n, e in (E.get("cr") or {}).items():
            d = DS(n)
            if d is None:
                _bump(stats, rep, f"{n} core abilities", False, where); continue
            before = list(d.get("cr") or [])
            cr = [x for x in before if _k(x) not in {_k(y) for y in e.get("rm") or []}]
            cr += [x for x in e.get("add") or [] if not any(_k(x) == _k(y) for y in cr)]
            d["cr"] = cr
            _bump(stats, rep, f"{n} core abilities", "applied" if cr != before else "already", where)
        for n, e in (E.get("tr") or {}).items():   # transport capacity text
            d = DS(n)
            ok = False
            if d is not None and d.get("tr") is not None:
                d["tr"], ok = _edit(d["tr"], e)
            _bump(stats, rep, f"{n} transport", ok, where)
        for n, v in (E.get("inv") or {}).items():
            d = DS(n)
            if d is None:
                _bump(stats, rep, f"{n} invulnerable save", False, where); continue
            st_ = "already" if d.get("inv") == v else "applied"
            d["inv"] = v
            _bump(stats, rep, f"{n} invulnerable save", st_, where)
        for n, models in (E.get("lo_m") or {}).items():
            u = UNIT(n)
            for mn, (lo, hi) in models.items():
                m = next((m for m in ((u or {}).get("lo") or {}).get("m") or [] if _k(m[0]) == _k(mn)), None)
                if m is None:
                    _bump(stats, rep, f"{n} model {mn}", False, where); continue
                st_ = "already" if (m[1], m[2]) == (lo, hi) else "applied"
                m[1], m[2] = lo, hi
                _bump(stats, rep, f"{n} model {mn}", st_, where)
        # ---- weapon profiles
        for n, weps in (E.get("wp") or {}).items():
            for wn, spec in weps.items():
                names = [m for m, d in f_ds.items() if any(_k(w[0]) == _k(wn) for w in d.get("wp") or [])] if n == "*" else [n]
                if not names:
                    _bump(stats, rep, f"*/{wn}", False, where)
                for m in names:
                    d = DS(m)
                    w = next((w for w in (d or {}).get("wp") or [] if _k(w[0]) in (_k(wn), _k(spec.get("n")))), None)
                    _bump(stats, rep, f"{m}/{wn}", _wp_apply(w, spec) if w is not None else False, where)
        # ---- detachments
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
                    before = json.dumps(s)
                    if "n" in e: s[0] = e["n"]
                    if "cp" in e: s[1] = e["cp"]
                    if "phase" in e: s[2] = e["phase"]
                    if "turn" in e: s[4] = e["turn"]
                    ok = "already"
                    for part in ("when", "target", "effect", "t"):
                        if part in e:
                            sub = {part: e[part]} if part != "t" else {k: e[k] for k in ("find", "t") if k in e}
                            s[5], ok2 = _edit(s[5], sub)
                            if not ok2:
                                ok = False; break
                    else:
                        ok = "applied" if json.dumps(s) != before else "already"
                _bump(stats, rep, f"{dn}/{sn}", ok, where)
            for en, e in (de.get("enh") or {}).items():
                x = next((x for x in d["enh"] if _k(x[0]) in (_k(en), _k(e.get("n")))), None)
                ok = False
                if x is not None:
                    before = json.dumps(x)
                    if "n" in e: x[0] = e["n"]
                    ok = "already"
                    if any(k in e for k in ("t", "add", "sub")):
                        x[2], ok = _edit(x[2], e)
                    if ok is not False:
                        ok = "applied" if json.dumps(x) != before else "already"
                _bump(stats, rep, f"{dn}/{en}", ok, where)
    return rep


# ---------------------------------------------------------------- Update Log card (every faction's official changes)
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "update_log.json")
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
