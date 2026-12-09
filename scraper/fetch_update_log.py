#!/usr/bin/env python3
"""GW rules site Update Log (https://40k-rules.warhammer-community.com/en/update-log) -> structured JSON.

Output: {"source", "fetched_at", "latest": "v1.7", "date": "December 9, 2026",
         "groups": [{"group": "Core Rules" | faction heading, "pub": "Codex: ...", "kind": "Errata"|"FAQs",
                     "title": item heading, "html": sanitized body (b/i/br), "text": plain}]}
Only the newest version block is parsed. Used by fetch_core_rules.py (core rules errata/FAQ overlay) and as the
reference list for scraper/overrides/errata.json.
usage: python3 scraper/fetch_update_log.py --out data/update_log.json [--html saved.html]
"""
import html as H, json, re, sys, urllib.request
from datetime import datetime, timezone
from bs4 import BeautifulSoup, NavigableString, Tag

URL = "https://40k-rules.warhammer-community.com/en/update-log"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36 muster-data"


def inline(n):
    if isinstance(n, NavigableString):
        return H.escape(str(n), quote=False).replace("\n", "<br>")
    if not isinstance(n, Tag) or n.name in ("script", "style", "svg", "button"):
        return ""
    inner = "".join(inline(c) for c in n.children)
    if n.name in ("b", "strong"):
        return f"<b>{inner}</b>" if inner.strip() else inner
    if n.name in ("i", "em"):
        return f"<i>{inner}</i>" if inner.strip() else inner
    if n.name == "br":
        return "<br>"
    if n.name == "li" and inner.strip():
        return "■ " + inner + "<br>"
    if n.name in ("p", "div") and inner.strip():
        return inner + "<br>"
    return inner


def plain(h):
    t = re.sub(r"<br>", "\n", h)
    t = H.unescape(re.sub(r"<[^>]+>", "", t))
    return re.sub(r"[ \t]+", " ", re.sub(r" *\n *", "\n", t)).strip()


def parse(src):
    s = BeautifulSoup(src, "lxml")
    main = s.find("main") or s.body
    vh = next((h for h in main.find_all("h2") if re.match(r"v\d+\.\d+\s+-\s+", h.get_text(" ", strip=True))), None)
    if vh is None:
        raise SystemExit("update log: no 'vX.Y - date' heading - layout changed?")
    m = re.match(r"(v\d+\.\d+)\s+-\s+(.+)", vh.get_text(" ", strip=True))
    out = {"source": URL, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "latest": m.group(1), "date": m.group(2).strip(), "items": []}
    group = pub = kind = None
    # every heading/item after the newest version heading, up to the next version heading
    for el in vh.find_all_next(["h2", "h3", "div"]):
        if el.name == "h2" and re.match(r"v\d+\.\d+\s+-\s+", el.get_text(" ", strip=True)):
            break
        cls = el.get("class") or []
        t = el.get_text(" ", strip=True)
        if el.name == "h3" and "text-4xl" in cls:
            group, pub, kind = t, None, None
        elif el.name == "h2":
            pub, kind = t, None
        elif el.name == "h3":
            kind = t
        elif el.name == "div" and "bg-accent" in cls:
            sp = el.find_all("span", recursive=False)
            title = sp[0].get_text(" ", strip=True) if sp else ""
            body = "".join(inline(c) for c in sp[1].children) if len(sp) > 1 else ""
            body = re.sub(r"(<br>\s*){3,}", "<br><br>", body).strip()
            body = re.sub(r"^(<br>)+|(<br>)+$", "", body)
            out["items"].append({"group": group, "pub": pub, "kind": kind, "title": title, "html": body, "text": plain(body)})
        elif el.name == "div" and t == "No changes." and group:
            pass
    return out


def main():
    a = sys.argv
    out = a[a.index("--out") + 1] if "--out" in a else "data/update_log.json"
    src = open(a[a.index("--html") + 1], encoding="utf-8").read() if "--html" in a else \
        urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": UA}), timeout=60).read().decode("utf-8")
    d = parse(src)
    if len(d["items"]) < 10:
        raise SystemExit(f"update log: only {len(d['items'])} items - layout changed?")
    json.dump(d, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    from collections import Counter
    print(f"update log {d['latest']} ({d['date']}): {len(d['items'])} items, "
          f"{dict(Counter(i['group'] for i in d['items']))}")


if __name__ == "__main__":
    main()
