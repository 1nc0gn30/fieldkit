"""Subprocess JSON-RPC 2.0 stdio protocol, security, SDK tool, and persistence tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
MCP_BIN = str(ROOT / "bin" / "fieldkit-mcp")


def run_stdio_session(
    lines: List[str],
    *,
    extra_env: Optional[Dict[str, str]] = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env:
        env.update(extra_env)
    payload = "\n".join(lines) + "\n"
    return subprocess.run(
        [sys.executable, MCP_BIN, "--stdio"],
        input=payload,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
        check=False,
    )


def parse_responses(stdout: str) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in stdout.splitlines() if line.strip()]


def test_mcp_protocol_lifecycle_notifications_resources_and_prompts():
    reqs = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
        # Notification: MUST produce ZERO stdout response
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 99}}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 4, "method": "resources/list"}),
        json.dumps({"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": "fieldkit://templates/industrial_pump"}}),
        json.dumps({"jsonrpc": "2.0", "id": 6, "method": "resources/read", "params": {"uri": "fieldkit://etc/passwd"}}),
        json.dumps({"jsonrpc": "2.0", "id": 7, "method": "prompts/list"}),
    ]
    proc = run_stdio_session(reqs)
    assert proc.returncode == 0, proc.stderr
    responses = parse_responses(proc.stdout)
    # Exactly 7 responses for 7 requests with ids (0 replies for 2 notifications!)
    assert [r["id"] for r in responses] == [1, 2, 3, 4, 5, 6, 7]

    assert responses[0]["result"]["serverInfo"]["version"] == "2.0.0"
    assert responses[1]["result"] == {}
    tools = responses[2]["result"]["tools"]
    assert len(tools) == 10
    tool_names = {t["name"] for t in tools}
    assert tool_names == {
        "fieldkit_create_mission",
        "fieldkit_load_template",
        "fieldkit_get_mission_status",
        "fieldkit_progress_step",
        "fieldkit_evaluate_fov_frame",
        "fieldkit_vault_audit",
        "fieldkit_verify_raycast",
        "fieldkit_verify_voice_gate",
        "fieldkit_list_missions",
        "fieldkit_abort_mission",
    }

    resources = responses[3]["result"]["resources"]
    assert len(resources) == 4
    assert "breaker_switch_480v" in responses[4]["result"]["contents"][0]["text"]
    assert responses[5]["error"]["code"] == -32602
    assert responses[6]["result"] == {"prompts": []}


def test_mcp_protocol_resilience_against_crash_vectors_and_malformed_inputs():
    reqs = [
        "{bad json",
        "[1, 2, 3]",
        "null",
        '"hello"',
        json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": None}),
        json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": []}),
        json.dumps({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "fieldkit_create_mission", "arguments": None}}),
        # Empty steps must fail WITHOUT polluting ACTIVE_MISSIONS
        json.dumps({"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "fieldkit_create_mission", "arguments": {"mission_id": "bad-empty", "title": "Empty", "steps": []}}}),
        json.dumps({"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "fieldkit_get_mission_status", "arguments": {"mission_id": "bad-empty"}}}),
        # Path traversal attempt in template_name
        json.dumps({"jsonrpc": "2.0", "id": 15, "method": "tools/call", "params": {"name": "fieldkit_load_template", "arguments": {"template_name": "../../etc/passwd", "target_mission_id": "pwn"}}}),
        # Server MUST still be alive for ping
        json.dumps({"jsonrpc": "2.0", "id": 16, "method": "ping"}),
    ]
    proc = run_stdio_session(reqs)
    assert proc.returncode == 0, f"Server crashed: {proc.stderr}"
    responses = parse_responses(proc.stdout)
    assert len(responses) == 11

    assert responses[0]["error"]["code"] == -32700
    assert responses[1]["error"]["code"] == -32600
    assert responses[2]["error"]["code"] == -32600
    assert responses[3]["error"]["code"] == -32600
    assert responses[4]["error"]["code"] == -32602
    assert responses[5]["error"]["code"] == -32602

    assert responses[6]["result"]["isError"] is True
    assert "NoneType" not in responses[6]["result"]["content"][0]["text"]
    assert responses[7]["result"]["isError"] is True
    assert responses[8]["result"]["isError"] is True
    assert "not found" in responses[8]["result"]["content"][0]["text"]
    assert responses[9]["result"]["isError"] is True
    assert responses[10]["result"] == {}


def test_mcp_real_sdk_fov_raycast_voice_vault_list_abort():
    reqs = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "fieldkit_load_template", "arguments": {"template_name": "industrial_pump", "target_mission_id": "pump-1"}}}),
        # Empty FOV objects -> mismatch
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fieldkit_evaluate_fov_frame", "arguments": {"mission_id": "pump-1", "detected_objects": [], "hands_engaged": False}}}),
        # Unrelated objects -> mismatch
        json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "fieldkit_evaluate_fov_frame", "arguments": {"mission_id": "pump-1", "detected_objects": ["banana", "unicorn"], "hands_engaged": True}}}),
        # Real target + real 3D raycast pinch hit
        json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "fieldkit_evaluate_fov_frame", "arguments": {
            "mission_id": "pump-1",
            "detected_objects": ["breaker_switch_480v", "padlock"],
            "hands_engaged": True,
            "target_box": {"ymin": 0.2, "xmin": 0.3, "ymax": 0.6, "xmax": 0.7, "label": "breaker_switch_480v"},
            "thumb_tip": {"x": 0.45, "y": 0.35, "z": 0.01},
            "index_tip": {"x": 0.47, "y": 0.37, "z": 0.01},
        }}}),
        # Standalone 3D raycast tool
        json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "fieldkit_verify_raycast", "arguments": {
            "target_box": {"ymin": 0.2, "xmin": 0.3, "ymax": 0.6, "xmax": 0.7, "label": "valve"},
            "thumb_tip": {"x": 0.45, "y": 0.35, "z": 0.01},
            "index_tip": {"x": 0.47, "y": 0.37, "z": 0.01},
        }}}),
        # Voice gate fail-closed (unenrolled + negative distance)
        json.dumps({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "fieldkit_verify_voice_gate", "arguments": {"estimated_distance_meters": -5.0, "incoming_embedding": [1.0, 0.0, 0.0, 0.0]}}}),
        # Voice gate enroll + pass
        json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "fieldkit_verify_voice_gate", "arguments": {"estimated_distance_meters": 0.4, "enroll_embedding": [1.0, 0.0, 0.0, 0.0], "incoming_embedding": [0.99, 0.05, 0.0, 0.0]}}}),
        # Honest vault audit
        json.dumps({"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "fieldkit_vault_audit", "arguments": {}}}),
        # List missions & abort mission
        json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "fieldkit_list_missions", "arguments": {}}}),
        json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "fieldkit_abort_mission", "arguments": {"mission_id": "pump-1", "reason": "Residual voltage detected"}}}),
    ]
    proc = run_stdio_session(reqs)
    assert proc.returncode == 0, proc.stderr
    res = parse_responses(proc.stdout)

    fov_empty = json.loads(res[1]["result"]["content"][0]["text"])
    assert fov_empty["target_matched"] is False
    assert fov_empty["ready_to_advance"] is False

    fov_banana = json.loads(res[2]["result"]["content"][0]["text"])
    assert fov_banana["target_matched"] is False
    assert fov_banana["ready_to_advance"] is False

    fov_hit = json.loads(res[3]["result"]["content"][0]["text"])
    assert fov_hit["target_matched"] is True
    assert fov_hit["raycast_hit"] is True
    assert fov_hit["ready_to_advance"] is True
    assert isinstance(fov_hit["evaluation_latency_ms"], float)

    ray = json.loads(res[4]["result"]["content"][0]["text"])
    assert ray["raycast_hit"] is True
    assert ray["raycast_confidence"] == 0.95

    voice_fail = json.loads(res[5]["result"]["content"][0]["text"])
    assert voice_fail["is_near_field"] is False
    assert voice_fail["speaker_verified"] is False
    assert voice_fail["gate_passed"] is False

    voice_ok = json.loads(res[6]["result"]["content"][0]["text"])
    assert voice_ok["is_near_field"] is True
    assert voice_ok["speaker_verified"] is True
    assert voice_ok["gate_passed"] is True

    vault = json.loads(res[7]["result"]["content"][0]["text"])
    assert vault["has_cryptography"] is True
    assert "IN_MEMORY_SOFTWARE_RAM_KEY" in vault["key_management"]
    assert vault["zero_egress"] is True

    listed = json.loads(res[8]["result"]["content"][0]["text"])
    assert listed["mission_count"] == 1
    assert listed["missions"][0]["mission_id"] == "pump-1"

    aborted = json.loads(res[9]["result"]["content"][0]["text"])
    assert aborted["status"] == "ABORTED"
    assert "SAFETY ALERT" in (aborted["abort_prompt_speech"] or "")


def test_mcp_state_persistence_across_subprocess_restarts(tmp_path: Path):
    state_dir = tmp_path / "fk_state"
    env = {"FIELDKIT_STATE_DIR": str(state_dir)}

    p1 = run_stdio_session(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "fieldkit_load_template", "arguments": {"template_name": "datacenter_sweep", "target_mission_id": "persist-dc-1"}}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fieldkit_progress_step", "arguments": {"mission_id": "persist-dc-1", "verification_evidence": "Maglock verified"}}}),
        ],
        extra_env=env,
    )
    assert p1.returncode == 0, p1.stderr
    assert (state_dir / "missions.json").is_file()
    assert (state_dir.stat().st_mode & 0o777) == 0o700
    assert ((state_dir / "missions.json").stat().st_mode & 0o777) == 0o600

    # Separate fresh subprocess should reload mission at step 2/4
    p2 = run_stdio_session(
        [
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "fieldkit_get_mission_status", "arguments": {"mission_id": "persist-dc-1"}}}),
        ],
        extra_env=env,
    )
    assert p2.returncode == 0, p2.stderr
    status = json.loads(parse_responses(p2.stdout)[0]["result"]["content"][0]["text"])
    assert status["mission_id"] == "persist-dc-1"
    assert status["progress"] == "2/4"
    assert status["completed_steps"] == 1
