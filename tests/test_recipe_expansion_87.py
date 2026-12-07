import re

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_87, LIBRARY


def test_weeknight_methods_keep_individual_techniques_safety_and_timing():
    assert len(EXPANSION_87) == 8
    assert {row[2] for row in EXPANSION_87} == set(ANCHORS)
    earlier = LIBRARY[:LIBRARY.index(EXPANSION_87[0])]
    for index in (0, 1):
        assert not {r[index] for r in earlier} & {r[index] for r in EXPANSION_87}
    for _, _, key, extras, method, minutes in EXPANSION_87:
        assert len(extras) >= 4
        assert len({n for n, _, _ in extras}) == len(extras)
        assert all(re.fullmatch(r'[1-9][0-9]*(?:\.[0-9]+)?(?:g|ml|L|個|枚)', q) for _,q,_ in extras)
        assert len(method) == 3 and all(h and d for h,d in method)
        assert (minutes > 30) == (key in {"rice", "granola"})
    assert "75℃で1分以上" in EXPANSION_87[0][4][1][1]
    assert "少量炊飯に対応" in EXPANSION_87[1][4][0][1]
    assert "具の中心まで熱く" in EXPANSION_87[4][4][2][1]
    assert "約2時間" in EXPANSION_87[5][4][1][1]
    assert "袋麺を製品表示どおり" in EXPANSION_87[6][4][2][1]
