from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_99, LIBRARY

def test_batch99_complete_and_distinct_pantry_preparations():
    tokens = ("片面だけ焼いて", "最低炊飯量", "粒のまま", "200℃に予熱",
              "液状の卵が残らず", "焦げないよう様子を見ながら", "商品の指定量", "液をよく切る")
    assert Counter(row[2] for row in EXPANSION_99) == dict.fromkeys(ANCHORS,1)
    assert len(LIBRARY) == len({r[0] for r in LIBRARY}) == len({r[1] for r in LIBRARY})
    for row, expected in zip(EXPANSION_99, tokens, strict=True):
        rid, _, _, materials, steps, minutes = row
        assert 15 <= minutes <= 48 and len(steps)==3 and len({m[0] for m in steps})==3
        assert all(label and quantity and quantity!="適量" for label,quantity,_ in materials)
        assert expected in ' '.join(s for pair in steps for s in pair),rid
