from collections import Counter
from scripts.pantry_recipe_library import ANCHORS, EXPANSION_101, LIBRARY

def test_batch_101_methods_quantities_and_food_safety_signals():
    assert Counter(r[2] for r in EXPANSION_101)==dict.fromkeys(ANCHORS,1)
    assert len({r[0] for r in LIBRARY})==len(LIBRARY)
    signals=('中心75℃で1分以上','冷ましたゆで汁','豆の粒を残す','くぼみに小さじ1〜2杯',
             '鍋底の焼きつき','冷凍庫','卵に液状部分がなくなる','汁に入れず、別皿')
    for (slug,title,anchor,extras,steps,minutes),sig in zip(EXPANSION_101,signals,strict=True):
        assert slug.startswith(anchor+'-') and len(steps)==3 and 20<=minutes<=135
        assert len(extras)>=4 and len({p[0] for p in extras})==len(extras)
        assert sig in ' '.join(' '.join(step) for step in steps)
        assert all(q and len(q)<35 for _,q,_ in extras)
