"""Minimal React Server Components (Flight) payload parser for Next.js app-router pages."""
import json, re

def parse_rows(text):
    rows = {}
    if text.startswith('#'):  # newer Next.js prefixes the payload with '#'
        text = text[1:]
    i, n = 0, len(text)
    while i < n:
        m = re.compile(r'([0-9a-f]+):').match(text, i)
        if not m:
            nl = text.find('\n', i)
            if nl == -1: break
            i = nl + 1; continue
        rid = m.group(1); j = m.end()
        lm = re.compile(r'([ToOb])([0-9a-f]+),').match(text, j) if text[j:j+1] in 'ToOb' else None
        if lm:
            # length-prefixed chunk: T<hexlen>,<text>; o/O/b/... <hexlen>,<bytes> = a nested byte-stream chunk
            # (Next 16 embeds the segment-prefetch Flight stream inside a "$R" row as 'o' chunks; its row ids must
            # not leak into the outer stream). Length is in UTF-8 bytes.
            comma = lm.end() - 1
            ln = int(lm.group(2), 16)
            data = text[comma+1:].encode('utf-8')[:ln].decode('utf-8', 'ignore')
            if lm.group(1) == 'T':
                rows[rid] = data
            i = comma + 1 + len(data)
            continue
        nl = text.find('\n', j)
        if nl == -1: nl = n
        payload = text[j:nl]
        if payload[:1] in ('I', 'E', 'H', 'W', 'D'):
            rows[rid] = None
        else:
            try: rows[rid] = json.loads(payload)
            except Exception: rows[rid] = None
        i = nl + 1
    return rows

def resolve(rows, node, depth=0, seen=None):
    if depth > 400: return None
    if isinstance(node, str):
        # $L = lazy element, $Q = Map, $W = Set, $@ = promise (Next 16 nests the segment tree through $Q maps)
        m = re.fullmatch(r'\$[LQW@]?([0-9a-f]+)', node)
        if m and m.group(1) in rows:
            return resolve(rows, rows[m.group(1)], depth+1)
        if node.startswith('$$'): return node[1:]
        return node
    if isinstance(node, list):
        return [resolve(rows, x, depth+1) for x in node]
    if isinstance(node, dict):
        return {k: resolve(rows, v, depth+1) for k, v in node.items()}
    return node

def is_el(x):
    return isinstance(x, list) and len(x) == 4 and x[0] == '$' and isinstance(x[3], dict)

def text_of(x):
    if x is None or x is False or x is True: return ''
    if isinstance(x, (int, float)): return str(x)
    if isinstance(x, str): return '' if x == '$undefined' else x
    if is_el(x): return text_of(x[3].get('children'))
    if isinstance(x, list): return ''.join(text_of(c) for c in x)
    return ''
