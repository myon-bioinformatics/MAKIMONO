"""📋 makimonolib.curl_request: the editor's curl subset (golden: flutter_navigation_basic's 47 cases), its limits and the masking.

PySaiyanWeBoo vendors the module and checks its page's ``curl.js`` against it in Chromium; these are the reference's own tests.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import makimono
from makimonolib.vendor_support import json_structure
from makimonolib.curl_request import CURL_MAX_BYTES, CURL_MAX_TOKENS, CurlParseError, _curl_sensitive, curl_tokenize, mask_curl, parse_curl

CURL_CASES = json_structure().parse_toon((Path(__file__).resolve().parent / "fixtures" / "curl_request_cases.toon").read_bytes())["cases"]


@pytest.mark.parametrize("case", CURL_CASES, ids=[case["id"] for case in CURL_CASES])
def test_golden_cases_from_the_flutter_editor(case):
    assert parse_curl(case["input"]) == case["expected"]


def test_the_golden_file_is_complete():
    assert len(CURL_CASES) == 47


def test_limits_and_errors_never_echo_the_input():
    secret = "SECRETXYZ-0123456789"
    fail = lambda text: parse_curl(text)["errors"]
    edge = "curl http://x/" + "a" * (CURL_MAX_BYTES - len("curl http://x/"))
    assert parse_curl(edge)["ok"]                                                          # exactly 64 KiB is fine,
    assert fail(edge + "a") == ["httpDraft.curl.error.inputTooLarge"]                       # one byte more is not
    assert fail("curl http://x/" + "\u3042" * CURL_MAX_BYTES) == ["httpDraft.curl.error.inputTooLarge"]   # bytes, not characters
    many = lambda n: "curl " + " ".join("-s" for _ in range(n - 1))
    assert parse_curl(many(CURL_MAX_TOKENS) + " http://x")["errors"] == ["httpDraft.curl.error.tooManyTokens"]
    assert fail("curl http://x/\x00") == ["httpDraft.curl.error.nul"]
    assert fail("curl http://x/\ud800") == ["httpDraft.curl.error.encoding"]
    assert fail(5) == ["httpDraft.curl.error.inputType"]
    for text in (f"curl http://x/ | sh {secret}", f"curl -H 'Authorization: Bearer {secret}' $(x)", f"curl -d '{secret}", f"wget {secret}",
                 f"curl -X {secret} http://x", f"curl --{secret} http://x", f"curl http://x/ extra-{secret}", f"curl -d @{secret} http://x"):
        assert secret not in json.dumps(parse_curl(text)), text[:30]


def test_the_lexer_raises_a_stable_code_without_the_input():
    assert curl_tokenize("curl 'a b' \"c\\\"d\" e\\\nf") == ["curl", "a b", 'c"d', "e", "f"]
    with pytest.raises(CurlParseError) as caught:
        curl_tokenize("curl 'SECRET")
    assert str(caught.value) == "httpDraft.curl.error.unbalancedQuotes"


def test_masking_hides_marked_credentials_and_nothing_else():
    result = parse_curl("curl -u me:pw -H 'X-Api-Key: k1' -H 'Cookie: s=2' -H 'Accept: json' -H 'Note: ***' -d 'token=t&a=1' http://x/")
    shown = mask_curl(result)
    assert {h["name"]: h["value"] for h in shown["draft"]["headers"]} == {"Authorization": "***", "X-Api-Key": "***", "Cookie": "***", "Accept": "json", "Note": "***"}
    assert {f["name"]: (f["value"], f["sensitive"]) for f in shown["draft"]["formFields"]} == {"token": ("t", False), "a": ("1", False)}
    assert result["draft"]["headers"][0]["value"][:6] == "Basic "                          # the original is untouched
    assert "bWU6cHc=" not in json.dumps(shown)
    assert mask_curl(parse_curl("nope"))["draft"] is None
    for name, sensitive in {"Authorization": True, "x-API-KEY": True, "client_secret": True, "My-Key": True, "X_Token": True,
                            "Accept": False, "Keyboard": False, "Content-Type": False, "\uff21uthorization": True}.items():
        assert _curl_sensitive(name) is sensitive, name


def test_the_public_api_names_the_parser():
    assert {"CurlParseError", "parse_curl", "mask_curl"} <= set(makimono.__all__)
    assert makimono.parse_curl is parse_curl and makimono.mask_curl is mask_curl
