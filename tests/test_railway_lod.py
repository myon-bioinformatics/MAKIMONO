"""Offline source receipts; no live railway endpoint or custom graph engine."""
import hashlib
import json

import pytest

from makimonolib.adapters import railway_lod as rail
from makimonolib._cacherecycle import BinaryCache


def uri(value):
    return {"type": "uri", "value": rail.SOURCE + value}


def literal(value):
    return {"type": "literal", "value": value}


def station(key, name, geohash="xn76gyc"):
    return {"station": uri(key), "label": literal(name), "line": uri("line"),
            "company": uri("company"), "geohash": literal(geohash)}


def edge(a, b):
    return {"source": uri(a), "target": uri(b)}


def page(kind, rows, offset=0, limit=10):
    return {"kind": kind, "offset": offset, "limit": limit,
            "text": json.dumps({"results": {"bindings": rows}}, ensure_ascii=False)}


def test_projection_preserves_edges_not_name_or_geo_shortcuts(tmp_path):
    pages = [page("station", [station("a", "同名駅"), station("b", "同名駅"),
                              station("c", "目的地"), station("d", "孤立")]),
             page("ride", [edge("a", "c"), edge("a", "c")]),
             page("transfer", [edge("b", "c")]),
             page("redirect", [edge("alias", "a")])]
    # Reuse the pinned CCCC cache, no new serializer/cache policy.
    cache = BinaryCache(tmp_path)
    for p in pages:
        raw = p["text"].encode()
        key = hashlib.sha256(raw).hexdigest()
        cache[key] = raw
        p["text"] = cache.restore_verified(key, sha256=key, size=len(raw)).decode()
    result = rail.graph(pages)
    assert result["complete_page_sequence"]
    assert len(result["nodes"]) == 4
    assert result["edges"] == [
        {"source": rail.SOURCE + a, "kind": kind, "target": rail.SOURCE + b}
        for a, kind, b in [("a", "ride", "c"), ("alias", "redirect", "a"),
                           ("b", "transfer", "c")]]
    assert result["unresolved_endpoints"] == [rail.SOURCE + "alias"]
    assert result["license"] == "CC-BY-SA-4.0"
    assert result["pages"][0]["utf8_sha256"] == hashlib.sha256(pages[0]["text"].encode()).hexdigest()


def test_page_contract_and_partial_coverage():
    a = page("station", [station("a", "A")], limit=1)
    b = page("station", [], offset=1, limit=1)
    assert not rail.graph([a, b])["complete_page_sequence"]
    with pytest.raises(ValueError, match="contiguous"):
        rail.graph([b])
    with pytest.raises(ValueError, match="contiguous"):
        rail.graph([a, a])
    with pytest.raises(ValueError, match="conflicting"):
        rail.graph([page("station", [station("a", "A"), station("a", "B")])])
    with pytest.raises(ValueError, match="geohash"):
        rail.graph([page("station", [station("a", "A", "bad")])])


def test_query_and_malformed_source():
    q = rail.query("ride", offset=1000)
    assert "wdt:P197/rdf:value" in q["query"]
    assert "ORDER BY ?source ?target LIMIT 1000 OFFSET 1000" in q["query"]
    assert q["url"].startswith(rail.ENDPOINT + "?")
    with pytest.raises(ValueError):
        rail.query("ride", limit=True)
    with pytest.raises(ValueError, match="SPARQL"):
        rail.graph([{**page("ride", []), "text": "{}"}])
    with pytest.raises(ValueError, match="binding"):
        rail.graph([page("ride", [{"source": uri("a")}])])


def test_source_registry_offline():
    from makimonolib.source_access import default_registry
    registry = default_registry()
    out = registry.invoke("railway-lod", "graph", {"pages": [page("ride", [])]})
    assert out["data"]["edges"] == []
    assert not out["data"]["complete_page_sequence"]
    assert registry.invoke("railway-lod", "query", {"kind": "transfer"})["data"]["kind"] == "transfer"
