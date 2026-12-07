from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_96, LIBRARY

def test_eight_distinct_methods_include_cooking_time_and_safety_steps():
    assert Counter(row[2] for row in EXPANSION_96) == dict.fromkeys(ANCHORS, 1)
    required = ("75℃で1分以上", "生の乾燥黒豆はこの手順では使わない", "ゆで汁を大さじ3", "生の粉が残らない", "芽と緑色", "溶けた分は再冷凍しない", "添付スープはこの料理では使わない", "ピーラー")
    assert len({r[1] for r in LIBRARY}) == len(LIBRARY)
    for row, condition in zip(EXPANSION_96, required, strict=True):
        slug, _, _, extras, steps, minutes = row
        assert len(steps) == 3 and 15 < minutes <= 135
        assert all(label and quantity and quantity != "適量" for label, quantity, _ in extras)
        assert condition in " ".join(part for step in steps for part in step), slug
