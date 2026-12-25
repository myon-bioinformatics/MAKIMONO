"""The request editor's curl subset, parsed without running curl or touching the network.

MAKIMONO owns HTTP request intake (``parse_curl``) and the masking of credentials it marks
(``mask_curl``); PySaiyanWeBoo keeps only the panel that shows the draft (``curl_panel_html``)
and its page module ``curl.js``, which is checked against this reference on the golden file
``tests/fixtures/curl_request_cases.toon``. Ported from flutter_navigation_basic
python/curl_request.py @39d659e (the Flutter editor's lexer and rules; that golden file is its own).
Standard library only and no makimonolib imports, so consumers vendor it byte-for-byte.
"""

from __future__ import annotations

import base64, json, re
from typing import Any
from urllib.parse import parse_qsl

__all__ = ["CURL_MAX_BYTES", "CURL_MAX_TOKENS", "CurlParseError", "curl_tokenize", "parse_curl", "mask_curl"]

CURL_MAX_BYTES, CURL_MAX_TOKENS = 65_536, 4_096
_CURL_PREFIX = "httpDraft.curl."
_CURL_ASCII = {code: code - 0xFEE0 for code in range(0xFF01, 0xFF5F)} | {0x3000: 0x20, 0x2212: 0x2D}   # full-width forms, ideographic space, minus
_CURL_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_CURL_OPTIONS = {"-X": "method", "--request": "method", "--url": "url", "-H": "header", "--header": "header", "-d": "data", "--data": "data",
                 "--data-raw": "data", "--data-binary": "data", "--data-urlencode": "urlencode", "-u": "user", "--user": "user",
                 "-A": "agent", "--user-agent": "agent", "-e": "referer", "--referer": "referer"}
_CURL_IGNORED = frozenset({"-s", "-S", "-i", "-v", "-k", "--silent", "--show-error", "--include", "--verbose", "--insecure"})
_CURL_SECRET_NAMES = frozenset({"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key", "api-key", "x-auth-token",
                                "key", "sig", "sas"})
_CURL_SECRET_PARTS = ("api-key", "api_key", "token", "secret", "password", "signature", "credential", "access_key", "access-key",
                      "sharedaccesssignature")


class CurlParseError(ValueError):
    """A stable diagnostic code (``httpDraft.curl.error.*``); never contains the input, which may hold credentials."""


def _curl_fail(name: str) -> None:
    raise CurlParseError(_CURL_PREFIX + "error." + name)


def curl_tokenize(raw: str) -> list[str]:
    """Split like the editor's lexer: quotes group, ``\\`` before a newline continues the line, shell metacharacters are refused,
    nothing is expanded. (``shlex`` is not used: it eats unquoted backslashes that the editor keeps.)"""
    if not isinstance(raw, str):
        _curl_fail("inputType")
    try:
        size = len(raw.encode("utf-8"))
    except UnicodeEncodeError:
        _curl_fail("encoding")
    if size > CURL_MAX_BYTES:
        _curl_fail("inputTooLarge")
    if "\x00" in raw:
        _curl_fail("nul")
    text = raw.translate(_CURL_ASCII).strip()
    if not text:
        _curl_fail("empty")
    text = re.sub(r"\\\r?\n", " ", text)
    tokens: list[str] = []
    buf: list[str] = []
    quote, started, index = "", False, 0

    def flush() -> None:
        nonlocal started
        if started:
            tokens.append("".join(buf))
            if len(tokens) > CURL_MAX_TOKENS:
                _curl_fail("tooManyTokens")
            buf.clear()
            started = False

    while index < len(text):
        char = text[index]
        if quote:
            if char == quote:
                quote = ""
            elif quote == '"' and char == "\\" and index + 1 < len(text):
                index += 1
                following = text[index]
                if following not in '$`"\\\n':
                    buf.append("\\")
                buf.append(following)
            else:
                buf.append(char)
        elif char in "'\"":
            quote, started = char, True
        elif char in "`$|;<>":
            _curl_fail("shellMeta")
        elif char in " \t\r\n":
            flush()
        else:
            started = True
            buf.append(char)
        index += 1
    if quote:
        _curl_fail("unbalancedQuotes")
    flush()
    return tokens


def _curl_field(name: str, value: str, sensitive: bool = False) -> dict[str, Any]:
    return {"name": name, "value": value, "sensitive": sensitive}


def _curl_sensitive(name: str) -> bool:
    name = name.translate(_CURL_ASCII).strip().lower()
    return name in _CURL_SECRET_NAMES or name.endswith(("_key", "-key")) or any(part in name for part in _CURL_SECRET_PARTS)


def _curl_pairs(raw: str) -> list[dict[str, Any]]:
    # urllib would replace malformed UTF-8 and tolerate bad escapes; neither may silently change what the editor was given.
    if re.search(r"%(?![0-9a-fA-F]{2})", raw):
        _curl_fail("queryEncoding")
    try:
        return [_curl_field(name, value) for name, value in parse_qsl(raw, keep_blank_values=True, errors="strict", separator="&")]
    except UnicodeError:
        _curl_fail("queryEncoding")


def parse_curl(raw: str) -> dict[str, Any]:
    """``{"ok", "draft", "errors", "warnings"}`` for a curl command: method, url, headers, query, body mode and form fields.
    Fields carry ``sensitive`` (credentials by name or a masked ``***`` value); see ``mask_curl``. Nothing is sent."""
    errors: list[str] = []
    warnings: list[str] = []
    try:
        tokens = curl_tokenize(raw)
        if not tokens or tokens[0].lower() != "curl":
            _curl_fail("notCurl")
        method, explicit_method, url = "GET", False, None
        headers: list[dict[str, Any]] = []
        chunks: list[str] = []
        encoded: list[dict[str, Any]] = []
        use_get, index = False, 1
        while index < len(tokens):
            token = tokens[index]
            index += 1
            flag, sep, inline = token.partition("=") if token.startswith("--") else (token, "", "")
            kind = _CURL_OPTIONS.get(flag)
            if kind:
                if sep:
                    value = inline
                elif index < len(tokens):
                    value = tokens[index]
                    index += 1
                else:
                    errors.append(_CURL_PREFIX + "error.missingArg")
                    break
                if kind == "method":
                    candidate = value.strip().upper()
                    if candidate not in _CURL_METHODS:
                        errors.append(_CURL_PREFIX + "error.badMethod")
                    else:
                        method, explicit_method = candidate, True
                elif kind == "url":
                    url = value
                elif kind == "header":
                    name, colon, content = value.strip().partition(":")
                    name, content = name.strip(), content.strip()
                    if not colon or not name or any(c in name + content for c in "\r\n"):
                        errors.append(_CURL_PREFIX + "error.badHeader")
                    else:
                        headers.append(_curl_field(name, content, _curl_sensitive(name) or "***" in content))
                elif kind in ("data", "urlencode"):
                    at, eq = value.find("@"), value.find("=")
                    if value.startswith("@") or (kind == "urlencode" and at >= 0 and (eq < 0 or at < eq)):
                        errors.append(_CURL_PREFIX + "error.fileBody")
                    elif kind == "data":
                        chunks.append(value)
                    else:
                        name, _, content = value.partition("=")
                        encoded.append(_curl_field(name, content))
                elif kind == "user":
                    headers.append(_curl_field("Authorization", "Basic " + base64.b64encode(value.encode("utf-8")).decode("ascii"), True))
                    warnings.append(_CURL_PREFIX + "warn.basicAuthMapped")
                else:
                    headers.append(_curl_field("User-Agent" if kind == "agent" else "Referer", value))
            elif flag in ("-G", "--get"):
                use_get = True
            elif flag in ("-I", "--head"):
                method, explicit_method = "HEAD", True
            elif flag in ("-L", "--location"):
                warnings.append(_CURL_PREFIX + "warn.ignoredRedirect")
            elif flag in _CURL_IGNORED:
                warnings.append(_CURL_PREFIX + "warn.ignoredFlag")
            elif token.startswith("-") and len(token) > 1:
                errors.append(_CURL_PREFIX + "error.unsupportedFlag")
            elif url is not None:
                errors.append(_CURL_PREFIX + "error.extraPositional")
            else:
                url = token
        if errors:
            return {"ok": False, "draft": None, "errors": errors, "warnings": warnings}
        if url is None or not url.strip():
            _curl_fail("urlRequired")
        body_mode, raw_body, query, form = "none", "", [], []
        if encoded:
            if use_get:
                query = encoded
            else:
                body_mode, form = "formUrlEncoded", encoded
                method = method if explicit_method else "POST"
        elif chunks:
            joined = "&".join(chunks)
            if use_get:
                query = _curl_pairs(joined)
            else:
                method = method if explicit_method else "POST"
                content_type = next((h["value"].lower() for h in headers if h["name"].lower() == "content-type"), "")
                if "application/json" in content_type:
                    body_mode, raw_body = "json", joined
                elif "application/x-www-form-urlencoded" in content_type:
                    body_mode, form = "formUrlEncoded", _curl_pairs(joined)
                elif joined.lstrip().startswith(("{", "[")):
                    body_mode, raw_body = "json", joined
                elif "=" in joined:
                    body_mode, form = "formUrlEncoded", _curl_pairs(joined)
                else:
                    body_mode, raw_body = "raw", joined
        rows = lambda items: [item for item in items if item["name"] or item["value"]]
        return {"ok": True, "draft": {"method": method, "url": url.strip(), "headers": rows(headers), "query": rows(query),
                                      "bodyMode": body_mode, "rawBody": raw_body, "formFields": rows(form)},
                "errors": [], "warnings": warnings}
    except CurlParseError as error:
        return {"ok": False, "draft": None, "errors": [str(error)], "warnings": warnings}


def mask_curl(result: dict[str, Any]) -> dict[str, Any]:
    """A copy of ``parse_curl``'s result with every ``sensitive`` field's value replaced by ``***``, safe to show or copy.
    The raw body is not inspected: it may hold secrets that nothing marks, so do not paste real credentials."""
    masked = json.loads(json.dumps(result))
    for group in ("headers", "query", "formFields"):
        for field in (masked["draft"] or {}).get(group, []):
            if field["sensitive"]:
                field["value"] = "***"
    return masked
