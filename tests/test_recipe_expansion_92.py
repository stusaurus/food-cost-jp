from scripts.pantry_recipe_library import ANCHORS, EXPANSION_92, LIBRARY


def test_product_anchors_new_techniques_and_specific_safety():
    assert len(EXPANSION_92) == 8
    assert {r[2] for r in EXPANSION_92} == set(ANCHORS)
    old = LIBRARY[:LIBRARY.index(EXPANSION_92[0])]
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    for i in (0, 1):
        assert not {r[i] for r in old} & {r[i] for r in EXPANSION_92}
    for r in EXPANSION_92:
        assert len(r[3]) >= 5 and len(r[4]) == 3
        assert all(len(h) >= 8 and len(s) >= 25 for h, s in r[4])
    assert "アルコール0%" in EXPANSION_92[1][3][1][0]
    assert "すぐ冷蔵" in EXPANSION_92[3][4][1][1]
    assert "1歳未満には与えない" in EXPANSION_92[5][4][2][1]
    assert "硬い骨片" in EXPANSION_92[6][4][0][1]
    assert "生の粉っぽさ" in EXPANSION_92[7][4][1][1]
