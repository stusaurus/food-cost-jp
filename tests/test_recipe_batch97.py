from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_97, LIBRARY

def test_batch97_uses_eight_independent_methods_and_explicit_safety_notes():
    required = ("常温に置き続けない", "速やかに冷蔵する", "表示どおり加熱する", "中央までしっかり熱い", "石づきを切り落とす", "1歳未満には与えない", "アレルギーを確認する", "汁に入れず小鉢に")
    assert Counter(row[2] for row in EXPANSION_97) == dict.fromkeys(ANCHORS, 1)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY) == len({r[1] for r in LIBRARY})
    for row, note in zip(EXPANSION_97, required, strict=True):
        name, _, _, foods, steps, minutes = row
        assert 15 <= minutes <= 43 and len(steps) == 3
        assert all(food and quantity and quantity != "適量" for food, quantity, _ in foods)
        assert note in " ".join(segment for step in steps for segment in step), name
