from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from pantry_recipes import render_recipe_shelf, select_recipes
from pantry_recipe_seasons import RECIPE_SEASONS, SEASON_LABELS, MAFF_SEASONS, MAFF_VEGETABLES


def test_season_examples_use_the_exact_fresh_ingredient_and_not_a_guess():
    plans = {p["slug"]: p for p in select_recipes({}, datetime.now(timezone.utc).date())}
    assert len(plans) == 1000
    assert {s for s, _ in RECIPE_SEASONS.values()} == set(SEASON_LABELS)
    for slug, (season, ingredient) in RECIPE_SEASONS.items():
        assert ingredient in {e[0] for e in plans[slug]["extras"]}
        assert all(word not in ingredient for word in ("冷凍", "缶", "粉", "乾燥"))
    assert "oat-frozen-strawberry-crisp" not in RECIPE_SEASONS
    assert "cup-noodles-asparagus-can-warm-mustard-side" not in RECIPE_SEASONS


def test_search_index_and_no_script_options_keep_the_catalogue_and_categories():
    t = datetime(2026, 12, 2, tzinfo=timezone.utc)
    with TemporaryDirectory() as d:
        shelf = render_recipe_shelf({}, t, open_collection=True, collection_output=Path(d))
        indexed = next(Path(d).glob("search-v1-*/index.json"))
        result = json.loads(indexed.read_text())
        ids = {a[0] for a in result["rows"]}
        assert len(ids) == 997 and all(len(a) == 6 for a in result["rows"])
        assert result["seasons"] == {s: RECIPE_SEASONS[s][0] for s in ids & RECIPE_SEASONS.keys()}
        assert MAFF_SEASONS in shelf and MAFF_VEGETABLES in shelf
        assert shelf.count("data-recipe-season-filter") == 1
        assert shelf.count("data-recipe-season=") == 12
        assert 'data-recipe-total="1000"' in shelf
        for slug in RECIPE_SEASONS:
            assert f'href="#recipe-{slug}"' in shelf
            if slug in ids:
                c = json.loads((indexed.parent / (slug + ".json")).read_text())
                assert f'data-recipe-season="{RECIPE_SEASONS[slug][0]}"' in c["card"]
        packed = next(indexed.parent.glob("bucket-*.json"))
        assert any(k[0] in ids for k in json.loads(packed.read_text())["cards"])


def test_expansion_108_pairs_distinct_methods_with_real_measurements():
    from pantry_recipe_library import ANCHORS, EXPANSION_107, EXPANSION_108, LIBRARY, extra_ingredients

    assert len(EXPANSION_108) == 8
    assert len(LIBRARY) == 997
    assert {row[2] for row in EXPANSION_108} == set(ANCHORS)
    assert not ({row[0] for row in EXPANSION_107} & {row[0] for row in EXPANSION_108})
    patterns = ("切り口", "茶こし", "焼いたパン粉", "中心75℃", "小判形", "煮溶かす", "じゃがいも", "長芋")
    for recipe, pattern in zip(EXPANSION_108, patterns):
        slug, title, anchor, extras, steps, minutes = recipe
        assert len(steps) == 3 and pattern in (title + "".join(s for pair in steps for s in pair))
        assert len(extras) >= 4 and extra_ingredients(slug) == extras
        assert all(name and amount for name, amount, _ in extras)
        assert 14 <= minutes <= 65


def test_expansion_109_has_eight_distinct_methods_and_safe_ingredient_details():
    from pantry_recipe_library import ANCHORS, EXPANSION_109, LIBRARY, extra_ingredients

    assert len(LIBRARY) == 997
    assert {row[2] for row in EXPANSION_109} == set(ANCHORS)
    assert len({row[0] for row in EXPANSION_109}) == len({row[1] for row in EXPANSION_109}) == 8
    for recipe, term in zip(
        EXPANSION_109, ("みそ", "戻し水", "芯", "折り", "つぶ", "水切り", "こそげ", "ゆで汁")
    ):
        slug, _, _, extras, steps, minutes = recipe
        assert len(steps) == 3 and 15 <= minutes <= 65
        assert len(extras) >= 5 and all(name and amount for name, amount, _ in extras)
        assert term in "".join(heading + body for heading, body in steps)
        assert extra_ingredients(slug)


def test_expansion_110_includes_new_cooking_methods_and_thorough_egg_heating():
    from pantry_recipe_library import ANCHORS, EXPANSION_110, LIBRARY, extra_ingredients

    assert len(LIBRARY) == 997
    assert {row[2] for row in EXPANSION_110} == set(ANCHORS)
    assert len({row[0] for row in EXPANSION_110}) == len({row[1] for row in EXPANSION_110}) == 8
    for recipe, cue in zip(EXPANSION_110, ("75℃", "芯を取り出", "そぼろ", "75℃", "混ぜ込まず", "甘酢", "巻き終わり", "冷蔵庫")):
        slug, _, _, extras, steps, minutes = recipe
        assert len(steps) == 3 and 15 <= minutes <= 65
        assert len(extras) >= 5 and all(name and amount for name, amount, _ in extras)
        assert cue in " ".join((recipe[1], *(heading + body for heading, body in steps)))
        assert extra_ingredients(slug)

def test_wave111_covers_distinct_methods_for_all_eight_pantry_anchors():
    from pantry_recipe_library import ANCHORS, EXPANSION_111, LIBRARY
    assert {row[2] for row in EXPANSION_111} == set(ANCHORS)
    assert len({row[0] for row in EXPANSION_111}) == len({row[1] for row in EXPANSION_111}) == 8
    assert all(sum(candidate[0] == row[0] for candidate in LIBRARY) == 1 for row in EXPANSION_111)
    for row, cue in zip(EXPANSION_111, ("半量をへらでつぶし", "茎と食塩の半量", "パン粉は食べる直前", "ワッフル型", "巻き終わり", "冷凍庫で2時間", "スプーンの背", "切り目側")):
        assert len(row[4]) == 3
        assert cue in repr(row[4])


def test_wave112_covers_distinct_methods_for_all_eight_pantry_anchors():
    from pantry_recipe_library import ANCHORS, EXPANSION_112, LIBRARY
    assert {row[2] for row in EXPANSION_112} == set(ANCHORS)
    assert len({row[0] for row in EXPANSION_112}) == len({row[1] for row in EXPANSION_112}) == 8
    assert all(sum(candidate[0] == row[0] for candidate in LIBRARY) == 1 for row in EXPANSION_112)
    cues = ("三分の一", "一度だけ返して", "果汁が出た", "外側から2枚ずつ",
            "鍋肌にへら", "グラノーラを押しつける", "縦に小さく切れ目", "浮いた皮をむき")
    for row, cue in zip(EXPANSION_112, cues):
        assert len(row[4]) == 3 and any(cue in line for _, line in row[4])
        assert all(heading and instruction for heading, instruction in row[4])

def test_wave113_distinct_steps_cover_all_eight_pantry_anchors():
    from pantry_recipe_library import ANCHORS, EXPANSION_113, LIBRARY
    assert {row[2] for row in EXPANSION_113} == set(ANCHORS)
    assert len({row[0] for row in EXPANSION_113}) == len({row[1] for row in EXPANSION_113}) == 8
    cues = ("米の半面", "茎を先に", "衣をぬらさない", "空いた半面",
            "水溶き片栗粉", "上面だけ", "穴あきスプーン", "石づき")
    for row, cue in zip(EXPANSION_113, cues):
        assert sum(r[0] == row[0] for r in LIBRARY) == 1
        assert len(row[4]) == 3 and any(cue in line or cue in heading for heading, line in row[4])
