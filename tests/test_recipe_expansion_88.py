import re

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_88, LIBRARY


def test_stock_methods_keep_individual_techniques_and_full_time():
    assert len(EXPANSION_88) == 8
    assert {row[2] for row in EXPANSION_88} == set(ANCHORS)
    earlier = LIBRARY[:LIBRARY.index(EXPANSION_88[0])]
    for index in (0, 1):
        assert not {r[index] for r in earlier} & {r[index] for r in EXPANSION_88}
    for _, _, key, extras, method, minutes in EXPANSION_88:
        assert len(extras) >= 4
        assert len({n for n, _, _ in extras}) == len(extras)
        assert all(re.fullmatch(r'[1-9][0-9]*(?:\.[0-9]+)?(?:g|ml|L|個|枚)', qty) for _, qty, _ in extras)
        assert len(method) == 3 and all(head and detail for head, detail in method)
        assert (minutes > 30) == (key in {"rice", "granola"})
    for index, step, evidence in (
        (0, 1, "豆腐を粗く崩して"),
        (1, 0, "具入り炊飯に対応"),
        (2, 1, "弱火で色づけ"),
        (3, 0, "指定どおりに中まで加熱"),
        (4, 1, "先に表示どおりに加熱"),
        (5, 1, "約3時間"),
        (6, 1, "十分火が通るまで"),
        (7, 0, "包装に従って水で戻し"),
    ):
        assert evidence in EXPANSION_88[index][4][step][1]
