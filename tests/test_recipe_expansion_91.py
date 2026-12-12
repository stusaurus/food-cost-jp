import re

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_91, LIBRARY


def test_pantry_recipes_have_different_methods_and_full_time():
    assert len(EXPANSION_91) == 8
    assert {row[2] for row in EXPANSION_91} == set(ANCHORS)
    earlier = LIBRARY[:LIBRARY.index(EXPANSION_91[0])]
    for index in (0, 1):
        assert not {r[index] for r in earlier} & {r[index] for r in EXPANSION_91}
    for _,_,key,extras,method,minutes in EXPANSION_91:
        assert len(extras) >= 4
        assert len({n for n,_,_ in extras}) == len(extras)
        assert all(re.fullmatch(r'[1-9][0-9]*(?:\.[0-9]+)?(?:g|ml|L|個|枚)', q) for _,q,_ in extras)
        assert len(method) == 3 and all(head and detail for head,detail in method)
        assert (minutes > 30) == (key in {"rice","retort-curry","granola"})
    for i, j, text in [(0, 1, '4等分'), (1, 1, '黒酢を混ぜる'), (2, 1, '約30ml'), (3, 0, '200℃'), (4, 1, '厚さ1cm'), (5, 1, '30〜60分おき'), (6, 0, '戻し水は使わない'), (7, 0, '緑色が広い芋は使わない')]:
        assert text in EXPANSION_91[i][4][j][1]
