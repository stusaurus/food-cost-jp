from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_100, LIBRARY

def test_batch_100_explicit_distinct_methods_and_safety():
    assert Counter(row[2] for row in EXPANSION_100) == dict.fromkeys(ANCHORS, 1)
    assert len({row[0] for row in LIBRARY}) == len(LIBRARY)
    signals = ('豆の半分を鍋の中でつぶす','商品表示どおり冷蔵庫で戻しておく','骨がないかよく確認',
               '片栗粉を少しずつ','牛乳とは煮込まない','底と側面に薄く押す',
               '戻さず煮る指定','汁に入れず小皿')
    for (slug, title, anchor, amounts, steps, minutes), signal in zip(EXPANSION_100, signals, strict=True):
        assert slug.startswith(anchor+'-') and len(steps) == 3
        assert len(amounts) >= 5 and 15 <= minutes <= 60
        assert len({name for name, *_ in amounts}) == len(amounts)
        assert signal in ' '.join(step[1] for step in steps)
