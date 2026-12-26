"""Railway LOD: fixed, paged SELECT queries and offline sparse graph projection.

Acquire the result JSON with the caller's acquisition provider; keep the bytes
in CaChereCyCle. This module never fetches, invents connections or computes
travel times. Station IDs are source IRIs, not names or geohashes.
"""
import hashlib
import json
import re
from urllib.parse import urlencode

SOURCE = "https://uedayou.net/jrslod/"
ENDPOINT = SOURCE + "sparql/query"
LICENSE = "CC-BY-SA-4.0"
PREFIX = """PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX dc: <http://purl.org/dc/terms/>
"""
SELECTS = {
    "station": ('?station ?label ?line ?company ?geohash', '''
        ?station a <https://uedayou.net/jrslod/Class/駅> ;
            rdfs:label ?label ; wdt:P81 ?line ; wdt:P137 ?company ;
            <https://uedayou.net/jrslod/Property/geohash> ?geohash .
        FILTER(LANG(?label) = "ja" || LANG(?label) = "")
        '''),
    "ride": ('?source ?target', '?source wdt:P197/rdf:value ?target .'),
    "transfer": ('?source ?target', '?source wdt:P833 ?target .'),
    "redirect": ('?source ?target', '?source dc:isReplacedBy ?target .'),
}


def query(kind, offset=0, limit=1000):
    """A deterministic bounded query; the caller owns acquisition and retries."""
    if kind not in SELECTS:
        raise ValueError("unknown railway LOD query")
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 10000:
        raise ValueError("invalid railway LOD page")
    fields, body = SELECTS[kind]
    sparql = (f"{PREFIX}SELECT DISTINCT {fields} WHERE {{ {body} }} "
              f"ORDER BY {fields} LIMIT {limit} OFFSET {offset}")
    return {"kind": kind, "offset": offset, "limit": limit, "query": sparql,
            "url": ENDPOINT + "?" + urlencode({"query": sparql}),
            "accept": "application/sparql-results+json"}


def _value(row, field, term_type):
    try:
        term = row[field]
        value = term["value"]
        if term["type"] != term_type or not isinstance(value, str) or not value.strip():
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"invalid railway LOD binding: {field}") from None
    if term_type == "uri" and (not value.startswith(SOURCE) or value == SOURCE):
        raise ValueError(f"invalid railway LOD IRI: {field}")
    return value


def graph(pages):
    """Project ordered, saved SELECT JSON text to observed nodes and relations.

    Each page is {kind, offset, limit, text}. A complete page sequence starts
    at zero, has no gaps and ends in a short page for each of the four queries.
    This is NOT a snapshot-consistency or coverage guarantee. Missing endpoint
    metadata is reported, not joined by station name. Redirects are aliases,
    never ride or transfer edges. Every input text has a UTF-8 SHA-256 receipt.
    """
    if not isinstance(pages, list) or not pages or len(pages) > 256:
        raise ValueError("expected 1..256 railway LOD pages")
    nodes, edges, receipts, progress = {}, set(), [], {}
    for page in pages:
        if not isinstance(page, dict) or set(page) != {"kind", "offset", "limit", "text"}:
            raise ValueError("invalid railway LOD page record")
        kind, offset, limit = page["kind"], page["offset"], page["limit"]
        request = query(kind, offset, limit)
        text = page["text"]
        if not isinstance(text, str):
            raise ValueError("page text must be saved JSON text")
        raw = text.encode("utf-8")
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError("railway LOD page exceeds 16 MiB")
        try:
            data = json.loads(raw)
            rows = data["results"]["bindings"]
            if not isinstance(rows, list) or len(rows) > limit:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise ValueError("invalid SPARQL result page") from None
        previous, ended = progress.get(kind, (0, False))
        if ended or offset != previous:
            raise ValueError("railway LOD pages must be contiguous and ordered per kind")
        progress[kind] = (offset + len(rows), len(rows) < limit)
        for row in rows:
            if kind == "station":
                node = {"id": _value(row, "station", "uri"),
                        "name": _value(row, "label", "literal"),
                        "line": _value(row, "line", "uri"),
                        "company": _value(row, "company", "uri"),
                        "geohash": _value(row, "geohash", "literal")}
                if not re.fullmatch(r"[0123456789bcdefghjkmnpqrstuvwxyz]{7}", node["geohash"]):
                    raise ValueError("invalid railway LOD geohash")
                existing = nodes.setdefault(node["id"], node)
                if existing != node:
                    raise ValueError("conflicting station metadata")
            else:
                a, b = (_value(row, field, "uri") for field in ("source", "target"))
                edges.add((a, kind, b))
        receipts.append({"kind": kind, "offset": offset, "limit": limit,
                         "rows": len(rows), "url": request["url"], "utf8_bytes": len(raw),
                         "utf8_sha256": hashlib.sha256(raw).hexdigest()})
    missing = sorted({n for a, _, b in edges for n in (a, b)} - nodes.keys())
    return {"schema": "railway-lod-graph/1", "source": SOURCE, "license": LICENSE,
            "complete_page_sequence": all(progress.get(k, (0, False))[1] for k in SELECTS),
            "nodes": [nodes[k] for k in sorted(nodes)],
            "edges": [{"source": a, "kind": k, "target": b} for a, k, b in sorted(edges)],
            "unresolved_endpoints": missing, "pages": receipts}
