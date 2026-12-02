"""Tests for Shareable Mission Links (v2.1.0).

Pins the ?mission=&step= contract between the Copy Mission Link control, the
one-shot prefill applier (runs before the boot workbench render), the mission
allowlist/step clamping, the delegated click wiring, the real control IDs in
site/index.html and site/app.js, plus the 2.1.0 release version pins.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HTML = (REPO / "site" / "index.html").read_text()
JS = (REPO / "site" / "app.js").read_text()


def test_copy_button_present_and_wired():
    assert 'id="btnCopyMissionLink"' in HTML
    assert 'aria-label="Copy shareable mission link"' in HTML
    assert "getElementById('btnCopyMissionLink').addEventListener" in JS


def test_oneshot_prefill_applier():
    assert "function applyMissionFromURL()" in JS
    assert "function copyMissionLink(" in JS
    assert "function missionLinkFor(" in JS
    assert "missionLinkConsumed" in JS
    assert "applyMissionFromURL();" in JS


def test_prefill_runs_before_boot_render():
    apply_at = JS.index("applyMissionFromURL();")
    boot_at = JS.rindex("renderMissionWorkbench();")
    assert 0 < apply_at < boot_at


def test_mission_allowlisted_and_step_clamped():
    assert "hasOwnProperty.call(MISSIONS, mk)" in JS
    assert "Math.min(Math.max(st, 0)" in JS
    assert ".slice(0, MISSION_LINK_CAP)" in JS


def test_no_new_inline_handlers():
    assert HTML.count("onclick") == 0


def test_no_innerhtml_in_link_code():
    start = JS.index("function missionLinkFor(")
    end = JS.index("document.getElementById('btnCopyMissionLink')")
    assert "innerHTML" not in JS[start:end]


def test_version_pinned():
    assert 'version = "2.1.0"' in (REPO / "pyproject.toml").read_text()
    assert "Shareable Mission Links" in (REPO / "README.md").read_text()
    assert "Copy Mission Link" in HTML
