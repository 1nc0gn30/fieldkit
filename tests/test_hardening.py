"""Whiteboard #143 hardening: JSON-RPC contract edges, home-path hygiene, site esc."""
import json
import os
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

import sys
sys.path.insert(0, str(ROOT / "mcp"))
from fieldkit_mcp_server import (  # noqa: E402
    build_status_manifest,
    process_jsonrpc_message,
)


def rpc(method, params=None, rid=1):
    msg = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        msg["params"] = params
    return process_jsonrpc_message(json.dumps(msg))


def test_unknown_method_tool_resource_are_typed_errors():
    assert rpc("nope.method")["error"]["code"] == -32601
    r = rpc("tools/call", {"name": "no_such_tool", "arguments": {}})
    assert r["result"]["isError"] is True
    r = rpc("resources/read", {"uri": "fieldkit://etc/passwd"})
    assert r["error"]["code"] == -32602


def test_notifications_and_bad_shapes_stay_silent_or_typed():
    assert process_jsonrpc_message(json.dumps({"jsonrpc": "2.0", "method": "ping"})) is None
    assert rpc("ping", [], 2)["error"]["code"] == -32602
    assert rpc("ping", "str", 3)["error"]["code"] == -32602
    assert process_jsonrpc_message("[1,2]")["error"]["code"] == -32600


def test_tool_args_must_be_objects():
    r = rpc("tools/call", {"name": "fieldkit_create_mission", "arguments": [1, 2]}, 4)
    assert r["result"]["isError"] is True


def test_status_manifest_has_zero_home_paths():
    manifest = build_status_manifest()
    blob = json.dumps(manifest)
    home = os.path.expanduser("~")
    assert home not in blob, "manifest must never leak $HOME"
    assert manifest["install_mode"] in ("portable-repo", "/opt/fieldkit")


def test_site_has_zero_inline_handlers_and_escaped_dag():
    app = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"onclick\s*=", app), "zero inline onclick allowed"
    assert "function esc(str)" in app, "esc() helper required"
    assert "${esc(s.num)}" in app and "${esc(s.id)}" in app
    index = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"onclick\s*=", index)
