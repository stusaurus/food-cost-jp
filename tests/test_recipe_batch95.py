from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_95, LIBRARY

def test_eight_distinct_pantry_methods_keep_quantities_and_readiness_checks():
    assert Counter(row[2] for row in EXPANSION_95) == dict.fromkeys(ANCHORS, 1)
    expected = ["汁に沈めず", "最小量", "パン粉を直前に散らす", "芽や緑色", "耐熱の器", "75℃で1分以上", "添付スープはこの料理では使わない", "中まで火が通ったら"]
    assert len({r[1] for r in LIBRARY}) == len(LIBRARY)
    for row, condition in zip(EXPANSION_95, expected, strict=True):
        slug, _, _, extras, steps, minutes = row
        assert len(steps) == 3 and 15 < minutes < 75
        assert all(label and quantity and quantity != "適量" for label, quantity, _ in extras)
        assert condition in " ".join(part for step in steps for part in step), slug
