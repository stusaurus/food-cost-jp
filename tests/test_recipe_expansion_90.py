import re

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_90, LIBRARY


def test_pantry_recipes_have_different_methods_and_full_time():
    assert len(EXPANSION_90) == 8
    assert {row[2] for row in EXPANSION_90} == set(ANCHORS)
    earlier = LIBRARY[:LIBRARY.index(EXPANSION_90[0])]
    for index in (0, 1):
        assert not {r[index] for r in earlier} & {r[index] for r in EXPANSION_90}
    for _,_,key,extras,method,minutes in EXPANSION_90:
        assert len(extras) >= 4
        assert len({n for n,_,_ in extras}) == len(extras)
        assert all(re.fullmatch(r'[1-9][0-9]*(?:\.[0-9]+)?(?:g|ml|L|個|枚)', q) for _,q,_ in extras)
        assert len(method) == 3 and all(head and detail for head,detail in method)
        assert (minutes > 30) == (key in {"rice","retort-curry","granola"})
    for i, j, text in [(0, 1, '2本のスプーン'), (1, 1, '果汁を出す'), (2, 1, '穂先を崩さず'), (3, 0, '根元から1cm'), (4, 1, '棒状にする'), (5, 1, '75℃以上を1分保ち'), (6, 1, '中心まで十分に火を通す'), (7, 0, 'へたと種を外す')]:
        assert text in EXPANSION_90[i][4][j][1]
