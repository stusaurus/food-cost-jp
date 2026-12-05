"""Editorial timing notes verified against each existing recipe's steps.

The stored duration counts the wait only for rows in INCLUDED_WAIT. Do not
turn a condition (e.g. 1.5× rise) or a package instruction into a minute count.
"""
EXTRA_WAIT = {
    "granola-plum-agar-layered-dish": "冷蔵で冷やし固める 約1〜2時間",
    "pasta-tomato-granita-cold-spaghetti": "冷凍庫で固めてほぐす 約2〜3時間",
    "bag-noodles-red-lentil-cumin-broth": "レンズ豆の浸水（商品表示で必要な場合）",
    "bag-noodles-roasted-tea-ginger-wakame-bowl": "わかめの水戻し（商品表示で必要な場合）",
    "cup-noodles-bok-choy-koya-tofu-broth-side": "高野豆腐の水戻し（商品表示で必要な場合）",
    "rice-renkon-radish-vinegar-mixed-sushi": "炊飯器指定の浸水（炊飯コースに含まれない場合）",
    "granola-kiwi-grape-fruit-granita": "冷凍で固めて削る 約3時間",
    "pasta-strained-tomato-water-cold-basil": "冷蔵でこす 約45分",
    "curry-baked-kikurage-ganmo-side": "きくらげの水戻し（商品表示に従う）",
    "granola-yogurt-whey-cut-scones": "冷蔵で水切り 約2時間",
    "pasta-shiitake-kanten-dashi-cold-dice": "だし寒天を冷蔵で冷やし固める",
    "bag-black-vinegar-wood-ear-noodles": "きくらげの水戻し（商品表示に従う）",
    "curry-steamed-scallion-flower-roll": "生地が約1.5倍になるまで発酵",
    "granola-apple-black-tea-kanten-cup": "寒天を冷蔵で冷やし固める",
    "granola-blueberry-yogurt-bites": "中心まで冷凍で固める",
    "granola-cocoa-milk-pudding": "冷蔵で冷やし固める（商品表示が目安）",
    "granola-orange-strained-yogurt-glass": "冷蔵で水切り 約2時間",
    "granola-plain-yogurt-mini-cheesecake": "冷蔵で冷やし固める 2時間以上が目安",
    "noodle-shiitake-tororo-kombu-dipping": "しいたけの冷蔵での水戻し（商品表示に従う）",
    "oat-shiitake-soy-milk-potage": "しいたけの冷蔵での水戻し（商品表示に従う）",
    "oat-toasted-okara-carrot-simmer": "しいたけの冷蔵での水戻し（商品表示に従う）",
    "pack-rice-cucumber-shirasu-chilled-dashi": "だしを先に冷蔵で冷やす",
    "pack-rice-hijiki-warm-vinegar-salad": "ひじきの水戻し（商品表示に従う）",
    "pack-rice-scallop-snow-congee": "貝柱の冷蔵での水戻し（商品表示に従う）",
    "rice-griddle-soaked-rice-chive-crepes": "冷蔵で浸水 約4時間",
}
INCLUDED_WAIT = {
    "curry-chickpea-flour-skillet-slice-socca": "生地を冷蔵で休ませる時間（約30分）を含む",
    "rice-pea-cashew-saffron-absorption-pilaf": "炊き上がりの蒸らし（約10分）を含む",
    "curry-layered-yogurt-potato-griddle-flatbread": "生地を休ませる時間（約10分）を含む",
    "rice-eggplant-mushroom-inverted-pot": "米の浸水（約20分）と蒸らし（約10分）を含む",
    "rice-toasted-sesame-roasted-carrot-pressed-pockets": "炊いたご飯を蒸らす時間（約10分）を含む",
    "rice-roast-leek-pot-rice-with-lemon": "冷蔵で浸水する時間（約30分）を含む",
    "curry-pumpkin-layered-yogurt-mash": "冷蔵で水を切る時間（約20分）を含む",
    "rice-sakura-shrimp-scallion-steam-pan": "冷蔵で浸水する時間（約30分）を含む",
    "pasta-dried-tomato-hazelnut-crumb-baked": "トマトを湯で戻す時間（約10分）を含む",
    "granola-chocolate-bites": "冷蔵で固める時間を含む",
    "granola-fig-cocoa-fridge-salami": "冷蔵で固める時間（1時間以上）を含む",
    "granola-yogurt-freezer-bark": "冷凍で固める時間を含む",
    "oat-hojicha-soymilk-kanten": "冷蔵で固める時間（約1時間）を含む",
}
