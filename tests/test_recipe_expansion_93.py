from scripts.pantry_recipe_library import ANCHORS, EXPANSION_93, LIBRARY


def test_new_recipes_use_distinct_methods_and_safe_steps():
    assert len(EXPANSION_93) == 8
    assert {r[2] for r in EXPANSION_93} == set(ANCHORS)
    old = LIBRARY[:LIBRARY.index(EXPANSION_93[0])]
    for i in (0, 1):
        assert {r[i] for r in old}.isdisjoint({r[i] for r in EXPANSION_93})
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    assert all(len(r[3]) >= 5 and len(r[4]) == 3 for r in EXPANSION_93)
    text = lambda i: " ".join(s for _, s in EXPANSION_93[i][4])
    for i, q in ((0,"豆の部分まで火"),(1,"中心75℃で1分以上"),(2,"一部がきつね色"),(3,"芯に竹串"),
                 (4,"つぶしたコーン"),(5,"すぐ冷蔵"),(6,"別皿"),(7,"スプーンで種")):
        assert q in text(i)
