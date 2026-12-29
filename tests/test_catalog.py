"""Catalog search and category derivation tests."""

from __future__ import annotations

import pytest

from simready_to_web.catalog import (
    catalog_stats,
    category_for,
    load_catalog,
    resolve_assets,
    search,
)


def test_catalog_has_3285_assets():
    stats = catalog_stats()
    assert stats["asset_count"] == 3285
    assert stats["category_count"] >= 100
    assert len(load_catalog()) == 3285


def test_category_for_prefix():
    assert category_for("drum_steel_a01") == "drum"
    assert category_for("tools_jerryCan_c01") == "tools"
    assert category_for("grocery_appleCider_can_a01") == "grocery"
    assert category_for("fireExtinguisher_abc_a03") == "fireExtinguisher"


def test_search_drum():
    hits = search("drum", limit=20)
    names = [h.name for h in hits]
    assert "drum_steel_a01" in names
    assert all("drum" in h.name.lower() or "drum" in h.category.lower() for h in hits)


def test_search_category_filter():
    hits = search("can", category="grocery", limit=50)
    assert hits
    assert all(h.category.lower().startswith("grocery") or h.name.lower().startswith("grocery") for h in hits)


def test_search_limit():
    hits = search("a", limit=5)
    assert len(hits) == 5


def test_search_bad_limit():
    with pytest.raises(ValueError):
        search("drum", limit=0)


def test_resolve_assets_validates_catalog():
    names = resolve_assets(["drum_steel_a01", "tools_jerryCan_c01"])
    assert names == ["drum_steel_a01", "tools_jerryCan_c01"]


def test_resolve_assets_unknown():
    with pytest.raises(ValueError, match="Unknown asset"):
        resolve_assets(["definitely_not_a_real_asset_zz99"])


def test_resolve_assets_from_file(tmp_path):
    f = tmp_path / "list.txt"
    f.write_text("# comment\ndrum_steel_a01\n\ntools_jerryCan_c01\n", encoding="utf-8")
    names = resolve_assets([], from_file=f)
    assert names == ["drum_steel_a01", "tools_jerryCan_c01"]


def test_resolve_assets_dedupes():
    names = resolve_assets(["drum_steel_a01", "drum_steel_a01"])
    assert names == ["drum_steel_a01"]
