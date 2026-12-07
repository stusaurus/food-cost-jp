import re

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_86, LIBRARY


def test_familiar_weeknight_methods_are_distinct_and_timed():
    assert len(EXPANSION_86) == 8
    assert set(r[2] for r in EXPANSION_86) == set(ANCHORS)
    earlier = LIBRARY[:LIBRARY.index(EXPANSION_86[0])]
    assert not {r[0] for r in earlier} & {r[0] for r in EXPANSION_86}
    assert not {r[1] for r in earlier} & {r[1] for r in EXPANSION_86}
    for slug,title,key,extras,steps,minutes in EXPANSION_86:
        assert len(extras)>=3 and len(steps)==3
        assert all(re.fullmatch(r'[1-9][0-9]*(?:\.[0-9]+)?(?:g|ml|L|個|枚)|0\.[1-9][0-9]*g',q) for _,q,_ in extras)
        assert all(head and body for head,body in steps)
        assert minutes>30 if key=="rice" else minutes<=30
    assert "75℃で1分以上" in EXPANSION_86[0][4][1][1]
    assert "液状の部分がなくなる" in EXPANSION_86[1][4][1][1]
    assert "包装の加熱表示" in EXPANSION_86[2][4][0][1]
    assert "卵が完全に固まる" in EXPANSION_86[4][4][1][1]
