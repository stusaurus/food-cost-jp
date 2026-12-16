from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_103, LIBRARY


def test_batch_103_independent_methods_and_exact_safety_text():
    assert Counter(r[2] for r in EXPANSION_103) == dict.fromkeys(ANCHORS, 1)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    signals = ('中心75℃で1分以上', '小分けして速やかに冷ます',
               'りんごを崩さないよう', '衣が残るよう', 'ライム果汁', '食べる直前にグラノーラ',
               '中心75℃で1分以上', '汁に入れず、別皿')
    for (slug, title, anchor, extras, steps, minutes), signal in zip(EXPANSION_103, signals, strict=True):
        assert slug.startswith(anchor + '-') and len(steps) == 3 and 17 <= minutes <= 56
        assert len(extras) >= 5 and len({entry[0] for entry in extras}) == len(extras)
        assert signal in ' '.join(' '.join(step) for step in steps)
        assert all(quantity and len(quantity) < 35 for _, quantity, _ in extras)
