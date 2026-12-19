import re

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_89, LIBRARY


def test_pantry_recipes_have_different_methods_and_full_time():
    assert len(EXPANSION_89) == 8
    assert {row[2] for row in EXPANSION_89} == set(ANCHORS)
    earlier = LIBRARY[:LIBRARY.index(EXPANSION_89[0])]
    for index in (0, 1):
        assert not {r[index] for r in earlier} & {r[index] for r in EXPANSION_89}
    for _,_,key,extras,method,minutes in EXPANSION_89:
        assert len(extras) >= 4
        assert len({n for n,_,_ in extras}) == len(extras)
        assert all(re.fullmatch(r'[1-9][0-9]*(?:\.[0-9]+)?(?:g|ml|L|個|枚)', q) for _,q,_ in extras)
        assert len(method) == 3 and all(head and detail for head,detail in method)
        assert (minutes > 30) == (key in {"rice","oatmeal","granola"})
    for i, j, text in (
        (0, 1, "焼き目"),
        (1, 0, "少量炊飯に対応"),
        (2, 1, "葉にも十分火を通す"),
        (3, 1, "チーズが溶けるまで"),
        (4, 2, "加熱済みのオーツ"),
        (5, 1, "中心75℃で1分以上"),
        (6, 1, "卵が完全に固まり"),
        (7, 0, "太い筋を除く"),
    ):
        details = EXPANSION_89[i][4][j][1]
        assert text in details
