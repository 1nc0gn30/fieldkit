"""Unit tests for FieldKit SDK, MCP server, and CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sdk" / "python"))
sys.path.insert(0, str(ROOT / "mcp"))

from fieldkit import (  # noqa: E402
    BoundingBox,
    GestureDetector,
    LandmarkPoint,
    Mission,
    NearFieldVoiceGate,
    RaycastEvaluator,
    SovereignBiometricVault,
)
import fieldkit_mcp_server  # noqa: E402


def test_mission_templates_load_and_advance():
    tpl = ROOT / "templates" / "industrial-repair" / "mission.yaml"
    mission = Mission.from_yaml_file(str(tpl))
    assert mission.title
    assert len(mission.ordered_step_ids) >= 1
    assert not mission.is_finished
    while not mission.is_finished:
        mission.advance("verified")
    assert mission.is_finished
    assert mission.progress_percentage == 100.0


def test_raycast_and_pinch_geometry():
    target = BoundingBox(ymin=0.2, xmin=0.3, ymax=0.6, xmax=0.7, label="breaker")
    thumb = LandmarkPoint(x=0.45, y=0.35, z=0.01)
    index = LandmarkPoint(x=0.47, y=0.37, z=0.01)
    assert GestureDetector.is_pinch(thumb, index)
    cx, cy = GestureDetector.get_pinch_centroid(thumb, index)
    assert abs(cx - 0.46) < 1e-6 and abs(cy - 0.36) < 1e-6
    manipulating, conf = RaycastEvaluator.verify_manipulation(target, thumb, index)
    assert manipulating is True
    assert conf >= 0.9


def test_voice_gate_speaker_and_proximity():
    gate = NearFieldVoiceGate(min_similarity_threshold=0.82)
    gate.enroll_voiceprint([1.0, 0.0, 0.0, 0.0])
    assert gate.verify_speaker([0.99, 0.05, 0.0, 0.0]) is True
    assert gate.verify_speaker([0.0, 1.0, 0.0, 0.0]) is False
    assert gate.is_near_field(0.5) is True
    assert gate.is_near_field(2.0) is False


def test_biometric_vault_audit():
    vault = SovereignBiometricVault()
    vault.store_identity("op-test", {"callsign": "alpha", "clearance": "level_5"})
    manifest = vault.export_audit_manifest()
    assert manifest["enrolled_records"] == 1
    assert manifest["cloud_sync_enabled"] is False


def test_mcp_server_tools_and_lifecycle():
    tools = fieldkit_mcp_server.mcp_tools_list()
    names = {t["name"] for t in tools}
    assert {"fieldkit_load_template", "fieldkit_get_mission_status", "fieldkit_progress_step", "fieldkit_vault_audit"} <= names

    res = fieldkit_mcp_server.handle_call_tool(
        "fieldkit_load_template",
        {"template_name": "industrial_pump", "target_mission_id": "test-m1"},
    )
    assert not res.get("isError")

    status = fieldkit_mcp_server.handle_call_tool("fieldkit_get_mission_status", {"mission_id": "test-m1"})
    payload = json.loads(status["content"][0]["text"])
    assert payload["mission_id"] == "test-m1"
    assert payload["progress"] == "1/5"

    audit = fieldkit_mcp_server.handle_call_tool("fieldkit_vault_audit", {})
    assert "AES-256-GCM" in audit["content"][0]["text"]


def test_cli_symlink_and_subcommands():
    cli_bin = os.path.expanduser("~/.local/bin/fieldkit")
    exe = cli_bin if os.path.exists(cli_bin) else str(ROOT / "cli" / "fieldkit")

    help_res = subprocess.run([exe, "--help"], capture_output=True, text=True, check=False)
    assert help_res.returncode == 0
    assert "FieldKit Physical AI CLI" in help_res.stdout

    ray_res = subprocess.run([exe, "test-raycast"], capture_output=True, text=True, check=False)
    assert ray_res.returncode == 0
    assert "(0.46, 0.36)" in ray_res.stdout

    vault_res = subprocess.run([exe, "vault-audit"], capture_output=True, text=True, check=False)
    assert vault_res.returncode == 0
    assert "Zero-egress" in vault_res.stdout
