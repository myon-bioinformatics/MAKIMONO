"""MAKIMONO's public Python API. No runtime is started by importing this module."""

from importlib import import_module as _import_module

# Explicit public symbols; lazily return the owning implementation object.
# The implementation package is not an alternative public import surface.
_EXPORTS = {
    "JSExpr": "browser_entry",
    "await_": "browser_entry",
    "entry_module": "browser_entry",
    "js": "browser_entry",
    "new": "browser_entry",
    "NodeArgumentError": "esm",
    "call_node": "esm",
    "japanese_speech_wav": "kome_tts",
    "save_japanese_speech": "kome_tts",
    "voice_module": "kome_tts",
    "speech_voice_catalogue": "kome_tts",
    "python_room_source": "pyodide",
    "invoke_json": "pyodide",
    "prepare_model_file": "model_prepare",
    "verify_model_file": "model_prepare",
    "IntegrityError": "model_prepare",
    "owned_model_server": "model_runtime",
    "verify_model_runtime": "model_runtime",
    "LocalModelClient": "model_runtime",
    "ModelRuntimeError": "model_runtime",
    "Section": "markdown_lib",
    "parse_sections": "markdown_lib",
    "lookup_heading": "markdown_lib",
    "slugify": "markdown_lib",
    "load_markdown": "markdown_lib",
    "assert_markdown_provenance": "markdown_lib",
    "Registry": "source_access",
    "default_registry": "source_access",
    "fetch_snapshot": "source_access",
    "make_snapshot": "source_access",
    "extract_snapshot": "source_access",
    "read_media": "media_reading",
    "extract": "html_snapshot",
    "inspect_css": "css_inspect",
    "inspect_html_styles": "css_inspect",
    "execute": "portable_execution",
    "canonical_request": "portable_execution",
    "request_sha256": "portable_execution",
    "Session": "mcp_inprocess",
    "CurlParseError": "curl_request",
    "curl_tokenize": "curl_request",
    "parse_curl": "curl_request",
    "mask_curl": "curl_request",
    "browser_tools": "mcp_inprocess",
    "KeywordBackend": "jev_backend",
    "decide_route": "jev_router",
    "fetch_wikipedia_article": "wikipedia_tool",
    "fetch_wikipedia_section": "wikipedia_tool",
    "fetch_pixiv_dictionary_article": "pixiv_dictionary_tool",
    "fetch_pixiv_dictionary_section": "pixiv_dictionary_tool",
    "plan_ai_video": "ai_video_plan",
    "create_mcp": "server",
    "run_server": "server",
    "RustAdapterError": "rust_adapter",
    "RustCliAdapter": "rust_adapter",
    "RustPyO3Adapter": "rust_adapter",
    "RustCtypesAdapter": "rust_adapter",
    "RustDaemonAdapter": "rust_adapter",
    "call_rust_cli": "rust_adapter",
    "ensure_rust_worker": "rust_adapter",
    "open_rust_worker": "rust_adapter",
    "py_builtin_dispatch": "rust_adapter",
    "recommend_adapter": "rust_adapter",
    "pyo3_gateway_scaffold": "rust_adapter",
    "probe_adapters": "rust_adapter",
}
__all__ = tuple(_EXPORTS)


def __getattr__(name):
    try:
        owner = _EXPORTS[name]
    except KeyError:
        raise AttributeError(name) from None
    return getattr(_import_module(f"makimonolib.{owner}"), name)


def __dir__():
    return sorted(set(globals()) | set(__all__))


def main(argv=None):
    """Run a source request, or start the MCP server when no command is given."""
    import argparse, sys

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("command", nargs="?", choices=("source",),
                        help="read a source request; omit to start the MCP server")
    parser.add_argument("arguments", nargs=argparse.REMAINDER,
                        help="source arguments (source --help for details)")
    raw_args = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(raw_args)
    if args.command == "source":
        from makimonolib.source_access import main as source_main

        # REMAINDER removes "--"; retain it for source paths beginning with "-".
        return source_main(raw_args[raw_args.index(args.command) + 1:])
    from makimonolib.server import mcp, run_server

    run_server(mcp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
