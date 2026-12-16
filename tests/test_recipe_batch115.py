"""The 1000th recipe milestone must not turn padded duplicates into new entries."""
from pantry_recipe_library import EXPANSION_115, LIBRARY, extra_ingredients, recipe_specs
from pantry_recipe_timing import INCLUDED_WAIT


def test_wave_115_is_authored_unique_and_source_honest():
    rows = EXPANSION_115
    assert len(rows) == 4
    assert {row[2] for row in rows} == {"pack-rice", "rice", "pasta", "cup-noodles"}
    assert {x[0] for x in rows}.isdisjoint(x[0] for x in LIBRARY[:-4])
    assert len({r[1] for r in LIBRARY}) == len(LIBRARY) == 997
    specs = {row[0]: row for row in recipe_specs()}
    for slug, title, _, extras, method, mins in rows:
        assert extra_ingredients(slug) == extras
        assert all(len(h) >= 6 and len(step) > 25 for h, step in method)
        assert len(method) == 3 and mins in {16, 22, 36, 60}
        assert specs[slug][2] == title and "未確認" in specs[slug][-1]


def test_distinct_techniques_and_actual_waits():
    rows = {row[0]: str(row[4]) for row in EXPANSION_115}
    assert "中心75℃で1分以上" in rows["pack-rice-whole-bell-pepper-pork-rice-bake"]
    assert "炊飯時間" in INCLUDED_WAIT["rice-turnip-seared-shio-kombu-butter"]
    assert "パン粉を散らす" in rows["pasta-red-onion-anchovy-toasted-crumbs"]
    assert "中心まで十分に加熱" in rows["cup-noodles-tofu-okara-seaweed-skillet-discs"]
