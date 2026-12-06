from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from pantry_recipes import render_recipe_shelf, select_recipes
from pantry_recipe_seasons import RECIPE_SEASONS, SEASON_LABELS, MAFF_SEASONS, MAFF_VEGETABLES


def test_season_examples_use_the_exact_fresh_ingredient_and_not_a_guess():
    plans = {p["slug"]: p for p in select_recipes({}, datetime.now(timezone.utc).date())}
    assert len(plans) == 636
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
        assert len(ids) == 633 and all(len(a) == 6 for a in result["rows"])
        assert result["seasons"] == {s: RECIPE_SEASONS[s][0] for s in ids & RECIPE_SEASONS.keys()}
        assert MAFF_SEASONS in shelf and MAFF_VEGETABLES in shelf
        assert shelf.count("data-recipe-season-filter") == 1
        assert shelf.count("data-recipe-season=") == 12
        assert 'data-recipe-total="636"' in shelf
        for slug in RECIPE_SEASONS:
            assert f'href="#recipe-{slug}"' in shelf
            if slug in ids:
                c = json.loads((indexed.parent / (slug + ".json")).read_text())
                assert f'data-recipe-season="{RECIPE_SEASONS[slug][0]}"' in c["card"]
        packed = next(indexed.parent.glob("bucket-*.json"))
        assert any(k[0] in ids for k in json.loads(packed.read_text())["cards"])
