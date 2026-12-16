from collections import Counter

from scripts.pantry_recipe_library import ANCHORS, EXPANSION_102, LIBRARY


def test_batch_102_methods_quantities_and_food_safety_signals():
    assert Counter(r[2] for r in EXPANSION_102) == dict.fromkeys(ANCHORS, 1)
    assert len({r[0] for r in LIBRARY}) == len(LIBRARY)
    signals = ('中心75℃で1分以上', '小分けして速やかに冷ます', '半分をフォークで粗く崩して',
               'パン粉を小鍋で弱火', '乾燥豆や加糖の煮豆は使わない', '5歳以下に出さない',
               '商品表示の湯量と時間を優先', '汁に入れず、別皿')
    for (slug, title, anchor, extras, steps, minutes), signal in zip(EXPANSION_102, signals, strict=True):
        assert slug.startswith(anchor + '-') and len(steps) == 3 and 19 <= minutes <= 56
        assert len(extras) >= 5 and len({entry[0] for entry in extras}) == len(extras)
        assert signal in ' '.join(' '.join(step) for step in steps)
        assert all(quantity and len(quantity) < 35 for _, quantity, _ in extras)
