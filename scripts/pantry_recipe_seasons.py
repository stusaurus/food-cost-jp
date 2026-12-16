"""Small manually reviewed selection based on ordinary fresh produce, not a price/stock claim."""
MAFF_SEASONS = "https://www.maff.go.jp/j/syokuiku/kodomo_navi/learn/seasons1.html"
MAFF_VEGETABLES = "https://www.maff.go.jp/chushi/kids/yasai/attach/pdf/index-14.pdf"
SEASON_LABELS = {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"}
# Keep explicit SKU-independent recipe IDs and their featured fresh produce.
# Do not tag frozen/canned/powdered variants merely because a name matches.
RECIPE_SEASONS = {
    "pasta-lemon": ("spring", "アスパラガス"),
    "bag-noodles-mustard-asparagus-steam-rolled-omelet": ("spring", "アスパラガス（根元を除く）"),
    "pasta-asparagus-trim-broth-seared-tips": ("spring", "グリーンアスパラガス"),
    "pasta-cold": ("summer", "トマト"),
    "bag-noodles-pressed-cucumber-tahini-cold": ("summer", "きゅうり"),
    "pack-rice-cucumber-shirasu-chilled-dashi": ("summer", "きゅうり"),
    "rice-sweetpotato": ("autumn", "さつまいも"),
    "granola-sweet-potato-lemon-pressed-bites": ("autumn", "さつまいも"),
    "oatmeal-sweet-potato-savoury-griddle-pocket": ("autumn", "さつまいも（皮をむいたもの）"),
    "rice-saba": ("winter", "大根"),
    "rice-zosui-egg": ("winter", "白菜"),
    "pasta-salmon-milk": ("winter", "白菜"),
}
