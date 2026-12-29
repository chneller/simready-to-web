"""Selective download filtering + dry-run summary helpers."""

from __future__ import annotations

from simready_to_web.download import should_skip, summarize_tree


def test_skip_source_assets():
    assert should_skip("drum_steel_a01/source_assets/mesh.fbx")
    assert should_skip("drum_steel_a01/.thumbs/preview.png")
    assert should_skip("x/payloads/MuJoCo/model.xml")
    assert should_skip("x/instances_physx/foo")


def test_keep_simready_usd_and_textures():
    assert not should_skip("drum_steel_a01/simready_usd/sm_drum_steel_a01_01.usd")
    assert not should_skip("drum_steel_a01/Textures/albedo.png")


def test_summarize_tree_selective_vs_full():
    files = [
        {"type": "file", "path": "a/simready_usd/root.usd", "size": 1_000_000},
        {"type": "file", "path": "a/Textures/alb.png", "size": 500_000},
        {"type": "file", "path": "a/source_assets/huge.fbx", "size": 50_000_000},
        {"type": "directory", "path": "a/simready_usd"},
    ]
    summary = summarize_tree(files)
    assert summary["file_count_full"] == 3
    assert summary["file_count_selected"] == 2
    assert summary["selective_bytes"] == 1_500_000
    assert summary["full_bytes"] == 51_500_000
    assert summary["selective_mb"] == 1.5
    assert summary["skipped_mb"] == 50.0


def test_build_report_totals():
    from simready_to_web.export import build_report

    report = build_report(
        [
            {
                "asset": "a",
                "status": "ok",
                "selective_download_bytes": 1_000_000,
                "original_tris": 100,
                "safe_tris": 20,
                "final_glb_bytes": 10240,
                "export_seconds": 1.5,
            },
            {
                "asset": "b",
                "status": "failed",
                "selective_download_bytes": 0,
                "export_seconds": 0.1,
            },
        ]
    )
    assert report["totals"]["ok"] == 1
    assert report["totals"]["failed"] == 1
    assert report["totals"]["selective_download_mb"] == 1.0
    assert report["totals"]["final_glb_kb"] == 10.0
    assert report["totals"]["average_final_glb_kb"] == 10.0
