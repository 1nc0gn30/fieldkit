"""Comprehensive SDK, YAML template, security, and CLI tests for FieldKit v2.0.0."""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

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
    StateTransitionError,
)
import fieldkit.vault as vault_mod  # noqa: E402


@pytest.mark.parametrize(
    "rel_path,expected_steps",
    [
        ("templates/industrial-repair/mission.yaml", 5),
        ("templates/emergency-medical/mission.yaml", 5),
        ("templates/security-inspection/mission.yaml", 4),
    ],
)
def test_all_canonical_yaml_templates_load_and_advance(rel_path: str, expected_steps: int):
    tpl = ROOT / rel_path
    mission = Mission.from_yaml_file(str(tpl))
    assert mission.title
    assert len(mission.ordered_step_ids) == expected_steps
    assert not mission.is_finished
    steps_seen = 0
    while not mission.is_finished:
        mission.advance("verified")
        steps_seen += 1
        assert steps_seen <= expected_steps
    assert steps_seen == expected_steps
    assert mission.is_finished
    assert mission.progress_percentage == 100.0


def test_mission_dag_rejects_cycles_and_unknown_targets():
    cyclic = {
        "mission_id": "cycle-test",
        "title": "Cyclic Graph",
        "state_machine": {
            "initial_step": "a",
            "steps": [
                {"id": "a", "name": "Step A", "prompt_speech": "Do A", "on_success": "b"},
                {"id": "b", "name": "Step B", "prompt_speech": "Do B", "on_success": "a"},
            ],
        },
    }
    with pytest.raises(StateTransitionError, match="Cycle detected"):
        Mission.from_dict(cyclic)

    missing_target = {
        "mission_id": "missing-target",
        "title": "Broken Target",
        "state_machine": {
            "steps": [
                {"id": "a", "name": "Step A", "prompt_speech": "Do A", "on_success": "ghost"},
            ],
        },
    }
    with pytest.raises(StateTransitionError, match="does not exist"):
        Mission.from_dict(missing_target)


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

    structured = RaycastEvaluator.evaluate_pinch_targeting(target, thumb, index)
    assert structured["raycast_hit"] is True
    assert structured["raycast_confidence"] == 0.95
    assert structured["in_target_box"] is True


def test_voice_gate_fail_closed_and_bounds():
    gate = NearFieldVoiceGate(min_similarity_threshold=0.82)
    # Fail CLOSED when unenrolled
    assert gate.verify_speaker([1.0, 0.0, 0.0, 0.0]) is False
    assert gate.verify_speaker([0.0, 0.0, 0.0, 0.0]) is False

    # Distance bounds reject negative, NaN, Inf, and > 1.0
    assert gate.is_near_field(0.0) is True
    assert gate.is_near_field(0.5) is True
    assert gate.is_near_field(1.0) is True
    assert gate.is_near_field(-5.0) is False
    assert gate.is_near_field(-0.01) is False
    assert gate.is_near_field(1.5) is False
    assert gate.is_near_field(float("nan")) is False
    assert gate.is_near_field(float("inf")) is False

    gate.enroll_voiceprint([1.0, 0.0, 0.0, 0.0])
    assert gate.verify_speaker([0.99, 0.05, 0.0, 0.0]) is True
    assert gate.verify_speaker([0.0, 1.0, 0.0, 0.0]) is False
    assert gate.verify_speaker([0.0, 0.0, 0.0, 0.0]) is False
    assert gate.verify_speaker([float("nan"), 0.0, 0.0, 0.0]) is False
    assert gate.verify_speaker([1.0, 0.0]) is False


def test_biometric_vault_aes_gcm_and_honest_fail_closed(monkeypatch):
    vault = SovereignBiometricVault()
    vault.store_identity("op-test", {"callsign": "alpha", "clearance": "level_5"})
    recovered = vault.retrieve_identity("op-test")
    assert recovered == {"callsign": "alpha", "clearance": "level_5"}

    manifest = vault.export_audit_manifest()
    assert manifest["has_cryptography"] is True
    assert "AES-256-GCM" in manifest["cipher"]
    assert "IN_MEMORY_SOFTWARE_RAM_KEY" in manifest["key_management"]
    assert manifest["enrolled_records"] == 1
    assert manifest["cloud_sync_enabled"] is False
    assert manifest["memory_zeroized_on_clear"] is True
    assert manifest["zero_egress"] is True
    assert manifest["security_warning"] is False

    vault.clear()
    assert vault.retrieve_identity("op-test") is None
    assert vault.export_audit_manifest()["enrolled_records"] == 0

    # Fail closed when HAS_CRYPTO is False unless allow_insecure_simulation=True
    monkeypatch.setattr(vault_mod, "HAS_CRYPTO", False)
    with pytest.raises(RuntimeError, match="cryptography package is required"):
        SovereignBiometricVault()

    sim_vault = SovereignBiometricVault(allow_insecure_simulation=True)
    sim_manifest = sim_vault.export_audit_manifest()
    assert sim_manifest["has_cryptography"] is False
    assert sim_manifest["cipher"] == "INSECURE_SIMULATION_XOR_ONLY"
    assert sim_manifest["security_warning"] is True


def test_cli_flags_json_piping_and_zero_home_leaks():
    cli_exe = str(ROOT / "cli" / "fieldkit")
    mcp_exe = str(ROOT / "bin" / "fieldkit-mcp")

    for cmd in (
        [cli_exe, "--version"],
        [cli_exe, "--help"],
        [cli_exe, "--status", "--json"],
        [cli_exe, "--json"],
        [cli_exe, "vault-audit", "--json"],
        [cli_exe, "test-raycast", "--json"],
        [cli_exe, "mcp", "--status", "--json"],
        [mcp_exe, "--version"],
        [mcp_exe, "--status", "--json"],
    ):
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        assert res.returncode == 0, f"Command {cmd} failed: {res.stderr}"
        assert "\x1b[" not in res.stdout, f"ANSI escape leaked in non-TTY stdout for {cmd}"
        assert "/home/" not in res.stdout, f"Home path leaked in stdout for {cmd}"
        if "--json" in cmd:
            parsed = json.loads(res.stdout)
            assert isinstance(parsed, dict)


def test_cli_interactive_run_and_abort():
    cli_exe = str(ROOT / "cli" / "fieldkit")
    tpl = str(ROOT / "templates" / "security-inspection" / "mission.yaml")
    res = subprocess.run(
        [cli_exe, "--no-color", "run", tpl],
        input="\n\n\n\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "MISSION COMPLETE" in res.stdout

    abort_res = subprocess.run(
        [cli_exe, "--no-color", "run", tpl],
        input="abort\n",
        capture_output=True,
        text=True,
        check=False,
    )
    assert abort_res.returncode == 0
    assert "aborted" in abort_res.stdout.lower()


def test_chroot_wrappers_execute_cleanly():
    chroot_bin = ROOT.parent / "zoth-os" / "config" / "includes.chroot" / "usr" / "local" / "bin"
    chroot_cli = chroot_bin / "fieldkit"
    chroot_mcp = chroot_bin / "fieldkit-mcp"
    if not chroot_cli.is_file() or not chroot_mcp.is_file():
        pytest.skip("zoth-os chroot wrappers not present in this environment")

    clean_env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"}
    for exe in (chroot_cli, chroot_mcp):
        res = subprocess.run(
            [sys.executable, str(exe), "--status", "--json"],
            env=clean_env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, f"Chroot wrapper {exe} failed: {res.stderr}"
        payload = json.loads(res.stdout)
        assert payload["status"] == "ready"
        assert "/home/" not in res.stdout
