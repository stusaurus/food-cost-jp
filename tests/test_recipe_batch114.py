"""Do not let hand-authored recipes or unverified data fall through."""
from pantry_recipe_library import ANCHORS, EXPANSION_114, LIBRARY, extra_ingredients, recipe_specs
from pantry_recipe_timing import EXTRA_WAIT, INCLUDED_WAIT


def test_wave_114_has_eight_distinct_names_anchors_and_techniques():
    current = EXPANSION_114
    assert len(current) == 8
    assert {row[2] for row in current} == set(ANCHORS)
    assert all(len(row[4]) == 3 for row in current)
    wave_start = LIBRARY.index(current[0])
    assert LIBRARY[wave_start:wave_start + len(current)] == current
    assert {row[0] for row in current}.isdisjoint(row[0] for row in LIBRARY[:wave_start] + LIBRARY[wave_start + len(current):])
    assert len({row[1] for row in LIBRARY}) == len(LIBRARY)
    assert len({row[0] for row in LIBRARY}) == len(LIBRARY)
    for slug, title, category, extras, method, minutes in current:
        assert extra_ingredients(slug) == extras
        assert all(label and quantity for label, quantity, group in extras)
        assert any(x[0] == slug and x[2] == title and "未確認" in x[-1] for x in recipe_specs())
        assert 10 <= minutes <= 60
        assert all(len(heading) >= 6 and len(instruction) > 25 for heading, instruction in method)


def test_wave_114_keeps_wait_and_cooking_cues():
    by_slug = {row[0]: str(row[4]) for row in EXPANSION_114}
    assert "戻す時間" in EXTRA_WAIT["retort-curry-kiriboshi-aburaage-envelope"]
    assert "炊飯" in INCLUDED_WAIT["rice-crushed-cooked-rice-sesame-syrup-discs"]
    assert "小さく" in by_slug["rice-crushed-cooked-rice-sesame-syrup-discs"]
    assert "芽と緑色の部分" in by_slug["pasta-ume-potato-kale-rough-mash"]
    assert "もやしも生地も中心まで十分に火を通す" in by_slug["bag-noodles-rice-flour-bean-sprout-fritters"]
    assert "表示どおり加熱" in by_slug["oatmeal-crushed-broad-beans-potage-white-miso"]
