from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_98, LIBRARY

def test_batch98_food_safety_specific_steps_and_distinct_methods():
    tokens = ("75℃で1分以上", "種がないことを確認", "黒く焦がさない", "大きな団子にしない",
              "えのきに十分に火が通", "メープルシロップ", "素手で絞らない", "種を除き")
    assert Counter(row[2] for row in EXPANSION_98) == dict.fromkeys(ANCHORS, 1)
    assert len(LIBRARY) == len({r[0] for r in LIBRARY}) == len({r[1] for r in LIBRARY})
    for row, expected in zip(EXPANSION_98, tokens, strict=True):
        recipe_id, _, _, materials, steps, minutes = row
        assert 13 <= minutes <= 38 and len(steps) == 3
        assert all(label and quantity and quantity != "適量" for label,quantity,_ in materials)
        assert expected in ' '.join(s for pair in steps for s in pair), recipe_id
