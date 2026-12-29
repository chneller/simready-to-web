"""doctor --json schema tests."""

from __future__ import annotations

from simready_to_web.doctor import format_doctor_text, run_doctor


REQUIRED_IDS = {
    "python",
    "usd_core",
    "blender",
    "nodejs",
    "gltf_transform",
    "meshoptimizer",
    "curl",
}


def test_doctor_report_schema():
    report = run_doctor()
    data = report.to_dict()
    assert "ok" in data
    assert "version" in data
    assert "python" in data
    assert "platform" in data
    assert isinstance(data["checks"], list)
    assert len(data["checks"]) >= 7

    ids = {c["id"] for c in data["checks"]}
    assert REQUIRED_IDS.issubset(ids)
    assert "playwright" in ids

    for check in data["checks"]:
        assert set(check) >= {"id", "name", "ok", "required"}
        assert isinstance(check["ok"], bool)
        assert isinstance(check["required"], bool)
        if not check["ok"]:
            assert check.get("fix"), f"missing fix for {check['id']}"


def test_doctor_text_mentions_status():
    text = format_doctor_text(run_doctor())
    assert "simready-to-web" in text
    assert "Overall:" in text
    assert "[OK]" in text or "[MISS]" in text or "[OPT]" in text


def test_doctor_python_check_passes_here():
    report = run_doctor()
    py = next(c for c in report.checks if c.id == "python")
    assert py.ok is True
    node = next(c for c in report.checks if c.id == "nodejs")
    assert node.ok is True
