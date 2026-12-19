from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_94, LIBRARY

def test_eight_non_substitution_methods_have_authored_steps_and_usable_quantities():
    assert Counter(row[2] for row in EXPANSION_94) == dict.fromkeys(ANCHORS, 1)
    expected = {
        "pack-rice": ("十字", "米酢"),
        "rice": ("葉で包む", "常温に置かず"),
        "pasta": ("短く切って焼く", "ゆで汁"),
        "retort-curry": ("巻き終わり", "表示どおりに温め"),
        "oatmeal": ("とろみを作る", "わかめ"),
        "granola": ("75℃で1分以上", "速やかに冷蔵"),
        "bag-noodles": ("添付スープはこの料理では使わない", "ふたを"),
        "cup-noodles": ("戻し水を使える商品なら", "しいたけまで火"),
    }
    assert len(set(row[1] for row in LIBRARY)) == len(LIBRARY)
    for slug, title, cat, extras, steps, minutes in EXPANSION_94:
        assert len(steps) == 3 and 16 <= minutes <= 75
        assert all(label.strip() and quantity.strip() != "適量" for label, quantity, _ in extras)
        combined = " ".join(piece for step in steps for piece in step)
        assert all(part in combined for part in expected[cat]), slug
