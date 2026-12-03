"""Standard food reference values; never the selected offer's nutritional label.

Candidate rows are per 100 g edible portion before cooking.
Only independently audited, exact rows in VERIFIED_REFERENCE may be served.
Candidate URLs and values are not evidence of verification.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html import escape
import re

VERSION = "日本食品標準成分表（八訂）増補2023年"
NUTRIENTS = (
    ("energy", "エネルギー", "kcal", 0),
    ("protein", "たんぱく質", "g", 1),
    ("fat", "脂質", "g", 1),
    ("carbohydrate", "炭水化物", "g", 1),
    ("fiber", "食物繊維", "g", 1),
    ("salt", "食塩相当量", "g", 2),
)
# Exact category and recipe ingredient label; no inference from listing titles.
# Candidate data: unverified rows are not public nutrition values.
REFERENCE = {
    ("rice", "米（生米）"): ("01083", "精白米（うるち米・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01083_7&MODE=0", ("342","6.1","0.9","77.6","0.5","0")),
    ("pasta", "乾燥スパゲッティ"): ("01063", "マカロニ・スパゲッティ（乾）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01063_7&MODE=0", ("347","12.9","1.8","73.1","5.4","0")),
    ("oatmeal", "オートミール"): ("01004", "オートミール（乾・調理前）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01004_7&MODE=0", ("350","13.7","5.7","69.1","9.4","0")),
    ("extra", "キャベツ"): ("06061", "キャベツ（結球葉・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06061_7&MODE=0", ("23","1.2","0.1","5.2","1.8","0")),
    ("extra", "小松菜"): ("06086", "小松菜（葉・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06086_7", ("13","1.5","0.2","2.4","1.9","0")),
    ("extra", "トマト"): ("06182", "赤色トマト（果実・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06182_7&MODE=0", ("20","0.7","0.1","4.7","1.0","0")),
    ("extra", "鶏むね肉"): ("11220", "若どり・むね・皮なし・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11220_7&MODE=0", ("105","23.3","1.9","0.1","0","0.1")),
    ("extra", "鶏ひき肉"): ("11230", "鶏ひき肉・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11230_7", ("171","17.5","12.0","0","0","0.1")),
    ("extra", "豚ひき肉"): ("11163", "豚ひき肉・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11163_7", ("209","17.7","17.2","0.1","0","0.1")),
    ("extra", "さば水煮缶"): ("10164", "さば類・缶詰・水煮", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10164_7&MODE=0", ("174","20.9","10.7","0.2","0","0.9")),
    ("extra", "油揚げ"): ("04040", "油揚げ・油抜き前", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04040_6", ("377","23.4","34.4","0.4","1.3","0")),
    ("extra", "卵"): ("12004", "鶏卵・全卵・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=12_12004_7&MODE=0", ("142","12.2","10.2","0.4","0","0.4")),
    ("extra", "牛乳"): ("13003", "普通牛乳", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13003_6&MODE=0", ("61","3.3","3.8","4.8","0","0.1")),
    ("extra", "無糖ヨーグルト"): ("13025", "ヨーグルト・全脂無糖", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13025_6", ("56","3.6","3.0","4.9","0","0.1")),
    ("extra", "にんじん"): ("06212", "にんじん・根・皮つき・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06212_8&MODE=0", ("35","0.7","0.2","9.3","2.8","0.1")),
    ("extra", "ほうれん草"): ("06267", "ほうれんそう・葉・通年平均・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06267_7", ("18","2.2","0.4","3.1","2.8","0")),
    ("extra", "しめじ"): ("08016", "ぶなしめじ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=8_08016_7", ("26","2.7","0.5","4.8","3.0","0")),
    ("extra", "まいたけ"): ("08028", "まいたけ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=08_08028_6", ("22","2.0","0.5","4.4","3.5","0")),
    ("extra", "バナナ"): ("07107", "バナナ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=07_07107_7", ("93","1.1","0.2","22.5","1.1","0")),
    ("extra", "りんご"): ("07176", "りんご・皮つき・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_07176_7", ("56","0.2","0.3","16.2","1.9","0")),
    ("extra", "木綿豆腐"): ("04032", "木綿豆腐", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04032_7&MODE=0&TYPE=print&WEIGHT=100", ("73","7.0","4.9","1.5","1.1","0")),
    ("extra", "絹ごし豆腐"): ("04033", "絹ごし豆腐", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04033_6", ("56","5.3","3.5","2.0","0.9","0")),
    ("extra", "かぼちゃ"): ("06048", "西洋かぼちゃ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06048_7", ("78","1.9","0.3","20.6","3.5","0")),
    ("extra", "玉ねぎ"): ("06153", "たまねぎ・りん茎・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06153_7", ("33","1.0","0.1","8.4","1.5","0")),
    ("extra", "ブロッコリー"): ("06263", "ブロッコリー・花序・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06263_7", ("37","5.4","0.6","6.6","5.1","0")),
    ("extra", "ツナ水煮缶（ライト）"): ("10260", "まぐろ類・水煮缶・ライトフレーク", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10260_7", ("70","16.0","0.7","0.2","0","0.5")),
    ("extra", "プロセスチーズ"): ("13040", "プロセスチーズ", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13040_8", ("313","22.7","26.0","1.3","0","2.8")),
    ("extra", "なたね油"): ("14008", "なたね油", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=14_14008_7", ("887","0","100","0","0","0")),
    ("extra", "こいくちしょうゆ"): ("17007", "こいくちしょうゆ", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17007_7", ("76","7.7","0","7.9",None,"14.5")),
    ("extra", "にんにく"): ("06223", "にんにく・りん茎・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06223_7&MODE=0", ("129","6.4","0.9","27.5","6.2","0")),
    ("extra", "いわし水煮缶"): ("10060", "いわし類・缶詰・水煮", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10060_7", ("168","20.7","10.6","0.1","0","0.8")),
    ("extra", "鶏もも肉（皮なし）"): ("11224", "若どり・もも・皮なし・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11224_7&MODE=0", ("113","19.0","5.0","0","0","0.2")),
    ("extra", "かつお・昆布だし（無加塩）"): ("17021", "荒節・昆布だし", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17021_7", ("2","0.3",None,"0.3",None,"0.1")),
    ("extra", "しょうが"): ("06103", "しょうが・根茎・皮なし・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06103_8&MODE=0", ("28","0.9","0.3","6.6","2.1","0")),
    ("extra", "蒸し大豆"): ("04081", "黄大豆・蒸し大豆", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04081_7", ("186","16.6","9.8","13.8","10.6","0.6")),
    ("extra", "さつまいも"): ("02045", "さつまいも・皮つき・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=2_02045_7", ("127","0.9","0.5","33.1","2.8","0.1")),
    ("extra", "米みそ（淡色辛みそ）"): ("17045", "米みそ・淡色辛みそ", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17045_7", ("182","12.5","6.0","21.9","4.9","12.4")),
    ("extra", "固形ブイヨン"): ("17027", "固形ブイヨン", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17027_7", ("233","7.0","4.3","42.1","0.3","43.2")),
    ("extra", "あさり水煮缶"): ("10283", "あさり・缶詰・水煮", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10283_7&MODE=0", ("102","20.3","2.2","1.9","0","1.0")),
    ("extra", "塩昆布"): ("09022", "塩昆布", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=9_09022_7&MODE=0", ("193","16.9","0.4","37.0","13.1","18.0")),
    ("extra", "きゅうり"): ("06065", "きゅうり・果実・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06065_6&MODE=0", ("13","1.0","0.1","3.0","1.1","0")),
    ("extra", "いりごま（黒）"): ("05018", "ごま・いり（一般）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=5_05018_7&MODE=0", ("605","20.3","54.2","18.5","12.6","0")),
    ("extra", "ホールトマト缶（食塩無添加）"): ("06184", "トマト・ホール・食塩無添加", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06184_7&MODE=0", ("21","0.9","0.2","4.4","1.3","0")),
    ("extra", "米酢"): ("17016", "米酢", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17016_7", ("46","0.2","0","7.4","0","0")),
    ("extra", "上白糖"): ("03003", "上白糖", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=3_03003_7&MODE=0", ("391","0","0","99.3","0","0")),
    ("extra", "食塩"): ("17012", "食塩", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17012_7", ("0","0","0","0","0","99.5")),
    ("extra", "なす"): ("06191", "なす・果実・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06191_7&MODE=0", ("18","1.1","0.1","5.1","2.2","0")),
    ("extra", "長ねぎ（白い部分）"): ("06226", "根深ねぎ・軟白・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06226_7&MODE=0", ("35","1.4","0.1","8.3","2.5","0")),
    ("extra", "たらこ"): ("10202", "すけとうだら・たらこ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10202_7&MODE=0", ("131","24.0","4.7","0.4","0","4.6")),
    ("extra", "乾燥唐辛子"): ("06172", "とうがらし・果実・乾", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06172_7&MODE=0", ("270","14.7","12.0","58.4","46.4","0")),
    ("extra", "有塩バター"): ("14017", "無発酵バター・有塩", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=14_14017_7&MODE=0", ("700","0.6","81.0","0.2","0","1.9")),
    ("extra", "ばらベーコン"): ("11183", "ぶた・ばらベーコン・加熱前", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11183_7&MODE=0", ("241","15.4","19.4","3.2","0","2.6")),
    ("extra", "パルメザンチーズ"): ("13038", "ナチュラルチーズ・パルメザン", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13038_7&MODE=0", ("445","44.0","30.8","1.9","0","3.8")),
    ("extra", "モッツァレラチーズ"): ("13056", "ナチュラルチーズ・モッツァレラ", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13056_7&MODE=0", ("269","18.4","19.9","4.2","0","0.2")),
}

# Independently transcribed from the actual MEXT general composition pages.
# Approval binds the complete row, including food identity, URL, all six values.
# Any change to a candidate row invalidates approval until reviewed again.
VERIFIED_REFERENCE = {
    ("rice", "米（生米）"): (("01083", "精白米（うるち米・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01083_7&MODE=0", ("342","6.1","0.9","77.6","0.5","0")), "2026-12-03"),
    ("pasta", "乾燥スパゲッティ"): (("01063", "マカロニ・スパゲッティ（乾）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01063_7&MODE=0", ("347","12.9","1.8","73.1","5.4","0")), "2026-12-03"),
    ("oatmeal", "オートミール"): (("01004", "オートミール（乾・調理前）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_01004_7&MODE=0", ("350","13.7","5.7","69.1","9.4","0")), "2026-12-03"),
    ("extra", "バナナ"): (("07107", "バナナ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=07_07107_7", ("93","1.1","0.2","22.5","1.1","0")), "2026-12-03"),
    ("extra", "卵"): (("12004", "鶏卵・全卵・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=12_12004_7&MODE=0", ("142","12.2","10.2","0.4","0","0.4")), "2026-12-03"),
    ("extra", "牛乳"): (("13003", "普通牛乳", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13003_6&MODE=0", ("61","3.3","3.8","4.8","0","0.1")), "2026-12-03"),
    ("extra", "無糖ヨーグルト"): (("13025", "ヨーグルト・全脂無糖", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13025_6", ("56","3.6","3.0","4.9","0","0.1")), "2026-12-03"),
    ("extra", "キャベツ"): (("06061", "キャベツ（結球葉・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06061_7&MODE=0", ("23","1.2","0.1","5.2","1.8","0")), "2026-12-03"),
    ("extra", "トマト"): (("06182", "赤色トマト（果実・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06182_7&MODE=0", ("20","0.7","0.1","4.7","1.0","0")), "2026-12-03"),
    ("extra", "にんじん"): (("06212", "にんじん・根・皮つき・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06212_8&MODE=0", ("35","0.7","0.2","9.3","2.8","0.1")), "2026-12-03"),
    ("extra", "なたね油"): (("14008", "なたね油", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=14_14008_7", ("887","0","100","0","0","0")), "2026-12-03"),
    ("extra", "りんご"): (("07176", "りんご・皮つき・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=1_07176_7", ("56","0.2","0.3","16.2","1.9","0")), "2026-12-03"),
    ("extra", "かぼちゃ"): (("06048", "西洋かぼちゃ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06048_7", ("78","1.9","0.3","20.6","3.5","0")), "2026-12-03"),
    ("extra", "ブロッコリー"): (("06263", "ブロッコリー・花序・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06263_7", ("37","5.4","0.6","6.6","5.1","0")), "2026-12-03"),
    ("extra", "鶏むね肉"): (("11220", "若どり・むね・皮なし・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11220_7&MODE=0", ("105","23.3","1.9","0.1","0","0.1")), "2026-12-03"),
    ("extra", "鶏もも肉（皮なし）"): (("11224", "若どり・もも・皮なし・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11224_7&MODE=0", ("113","19.0","5.0","0","0","0.2")), "2026-12-03"),
    ("extra", "さば水煮缶"): (("10164", "さば類・缶詰・水煮", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10164_7&MODE=0", ("174","20.9","10.7","0.2","0","0.9")), "2026-12-03"),
    ("extra", "木綿豆腐"): (("04032", "木綿豆腐", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04032_7&MODE=0&TYPE=print&WEIGHT=100", ("73","7.0","4.9","1.5","1.1","0")), "2026-12-03"),
    ("extra", "絹ごし豆腐"): (("04033", "絹ごし豆腐", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04033_6", ("56","5.3","3.5","2.0","0.9","0")), "2026-12-03"),
    ("extra", "こいくちしょうゆ"): (("17007", "こいくちしょうゆ", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17007_7", ("76","7.7","0","7.9",None,"14.5")), "2026-12-03"),
    ("extra", "にんにく"): (("06223", "にんにく・りん茎・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06223_7&MODE=0", ("129","6.4","0.9","27.5","6.2","0")), "2026-12-03"),
    ("extra", "しめじ"): (("08016", "ぶなしめじ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=8_08016_7", ("26","2.7","0.5","4.8","3.0","0")), "2026-12-03"),
    ("extra", "玉ねぎ"): (("06153", "たまねぎ・りん茎・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06153_7", ("33","1.0","0.1","8.4","1.5","0")), "2026-12-03"),
    ("extra", "かつお・昆布だし（無加塩）"): (("17021", "荒節・昆布だし", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17021_7", ("2","0.3",None,"0.3",None,"0.1")), "2026-12-03"),
    ("extra", "ツナ水煮缶（ライト）"): (("10260", "まぐろ類・水煮缶・ライトフレーク", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10260_7", ("70","16.0","0.7","0.2","0","0.5")), "2026-12-03"),
    ("extra", "プロセスチーズ"): (("13040", "プロセスチーズ", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=13_13040_8", ("313","22.7","26.0","1.3","0","2.8")), "2026-12-03"),
    ("extra", "食塩"): (("17012", "食塩", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17012_7", ("0","0","0","0","0","99.5")), "2026-12-03"),
    ("extra", "米酢"): (("17016", "米酢", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17016_7", ("46","0.2","0","7.4","0","0")), "2026-12-03"),
    ("extra", "豚ひき肉"): (("11163", "豚ひき肉・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=11_11163_7", ("209","17.7","17.2","0.1","0","0.1")), "2026-12-03"),
    ("extra", "ほうれん草"): (("06267", "ほうれんそう・葉・通年平均・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06267_7", ("18","2.2","0.4","3.1","2.8","0")), "2026-12-03"),
    ("extra", "まいたけ"): (("08028", "まいたけ・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=08_08028_6", ("22","2.0","0.5","4.4","3.5","0")), "2026-12-03"),
    ("extra", "蒸し大豆"): (("04081", "黄大豆・蒸し大豆", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=4_04081_7", ("186","16.6","9.8","13.8","10.6","0.6")), "2026-12-03"),
    ("extra", "固形ブイヨン"): (("17027", "固形ブイヨン", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=17_17027_7", ("233","7.0","4.3","42.1","0.3","43.2")), "2026-12-03"),
    ("extra", "小松菜"): (("06086", "小松菜（葉・生）", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06086_7", ("13","1.5","0.2","2.4","1.9","0")), "2026-12-03"),
    ("extra", "長ねぎ（白い部分）"): (("06226", "根深ねぎ・軟白・生", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=06_06226_7&MODE=0", ("35","1.4","0.1","8.3","2.5","0")), "2026-12-03"),
    ("extra", "いわし水煮缶"): (("10060", "いわし類・缶詰・水煮", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10060_7", ("168","20.7","10.6","0.1","0","0.8")), "2026-12-03"),
    ("extra", "塩昆布"): (("09022", "塩昆布", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=9_09022_7&MODE=0", ("193","16.9","0.4","37.0","13.1","18.0")), "2026-12-03"),
    ("extra", "ホールトマト缶（食塩無添加）"): (("06184", "トマト・ホール・食塩無添加", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=6_06184_7&MODE=0", ("21","0.9","0.2","4.4","1.3","0")), "2026-12-03"),
    ("extra", "あさり水煮缶"): (("10283", "あさり・缶詰・水煮", "https://fooddb.mext.go.jp/details/details.pl?ITEM_NO=10_10283_7&MODE=0", ("102","20.3","2.2","1.9","0","1.0")), "2026-12-03"),
}

def reference_extra(extra):
    """Only curated matches with explicit grams or narrowly supported conversions."""
    label, amount, _ = extra
    if not isinstance(amount, str):
        return None
    note = ""
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?g", amount):
        grams = Decimal(amount[:-1])
    elif label == "卵" and amount == "1個":
        grams = Decimal(50)
        note = "卵1個の可食部を50gと仮定した参考値。実際の大きさで変わります。"
    elif label == "バナナ" and amount in ("1本", "1/2本"):
        grams = Decimal(100 if amount == "1本" else 50)
        note = "バナナ1本の可食部を100gと仮定した参考値。実際の大きさで変わります。"
    elif label == "牛乳" and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?ml", amount):
        grams = Decimal(amount[:-2]) * Decimal("1.032")
        note = f"普通牛乳{amount}を{grams.normalize():f}gに換算（成分表備考：100mL＝103.2g）。"
    else:
        return None
    row = reference_portion(("extra", label, "total_weight_g", grams, "g"))
    if row and note:
        row["conversion_note"] = note
    return row

def reference_portion(spec):
    category, label, key, amount, unit = spec
    row = REFERENCE.get((category, label))
    approved = VERIFIED_REFERENCE.get((category, label))
    if not row or not approved or row != approved[0] or key != "total_weight_g" or unit != "g" or isinstance(amount, bool):
        return None
    try:
        grams = Decimal(str(amount))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not grams.is_finite() or grams <= 0:
        return None
    number, name, url, values = row
    result = {}
    for (field, _, _, _), raw in zip(NUTRIENTS, values):
        # Trace-only values have no numeric quantity; do not round them to zero.
        if raw is None:
            result[field] = None
            continue
        # Reject invalid numeric reference rows.
        try:
            value = Decimal(raw)
        except (InvalidOperation, ValueError, TypeError):
            return None
        if not value.is_finite() or value < 0:
            return None
        result[field] = value * grams / Decimal(100)
    if len(result) != len(NUTRIENTS) or all(v is None for v in result.values()):
        return None
    return {"number": number, "name": name, "url": url, "grams": grams, "values": result, "checked": approved[1]}

def reference_candidates(specs, extras=()):
    return [(spec[1], reference_portion(spec)) for spec in specs] + [
        (extra[0], reference_extra(extra)) for extra in extras
    ]

def coverage_summary(recipes):
    """Audit recipe and ingredient-line coverage, not nutrient completeness."""
    summary = {"recipes": 0, "recipes_with_reference": 0, "fully_mapped_recipes": 0,
               "ingredients": 0, "mapped_ingredients": 0}
    missing = {}
    for recipe in recipes:
        candidates = reference_candidates(recipe["ingredients"], recipe["extras"])
        n = sum(row is not None for _, row in candidates)
        summary["recipes"] += 1
        summary["recipes_with_reference"] += int(n > 0)
        summary["fully_mapped_recipes"] += int(bool(candidates) and n == len(candidates))
        summary["ingredients"] += len(candidates)
        summary["mapped_ingredients"] += n
        for label, row in candidates:
            if row is None:
                missing[label] = missing.get(label, 0) + 1
    summary["missing"] = dict(sorted(missing.items(), key=lambda item: (-item[1], item[0])))
    return summary

def render_reference_nutrition(specs, extras=()):
    # Material-line counts, not percentage of nutrients or mass.
    candidates = reference_candidates(specs, extras)
    references = [row for _, row in candidates if row is not None]
    missing = [label for label, row in candidates if row is None]
    if not references:
        return ""
    coverage = (f'<p>参考値の対象：材料{len(references)} / {len(candidates)}項目。'
                '重量は廃棄部を除いた調理前の可食部と仮定します。</p>')
    excluded = ('<p>未計算の材料：' + "、".join(escape(label) for label in missing) + '。</p>') if missing else ''
    sections = []
    for row in references:
        cells = []
        for field, label, unit, places in NUTRIENTS:
            raw = row["values"][field]
            value = "数値未確認" if raw is None else f"{raw.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)} {unit}"
            cells.append(f'<div><dt>{label}</dt><dd>{value}</dd></div>')
        assumptions = {
            "11220": "皮なしの若どりを仮定。皮つきでは値が異なります。",
            "11230": "ひき肉の脂肪割合は商品により異なります。",
            "11163": "ひき肉の脂肪割合は商品により異なります。",
            "10164": "標準的な水煮缶の可食部。汁の扱い・商品で値が異なります。",
            "04040": "油抜き前の重量・成分を仮定します。",
            "13025": "全脂無糖の標準品を仮定。低脂肪・無脂肪では値が異なります。",
            "06212": "皮つきの生にんじんを仮定します。",
            "08016": "しめじはぶなしめじを仮定します。",
            "07176": "芯を除いた皮つきのりんごを仮定します。",
            "06048": "西洋かぼちゃの生の可食部を仮定します。",
            "10260": "ライトフレークの水煮を使用。油漬け・汁の扱いで値が異なります。",
            "17007": "食物繊維は成分表で微量（Tr）のため数値を設定しません。",
            "17021": "食塩を加えていない天然抽出だしを使用。顆粒だし・濃縮つゆとは異なります。脂質は微量、食物繊維は数値未掲載です。",
            "10060": "標準的な水煮缶。汁の扱い・製品で値が異なります。",
            "10283": "水煮缶の標準値。製品や汁の扱いで値が異なります。",
            "09022": "塩昆布の食塩相当量は製品で異なります。",
            "05018": "黒いりごまに、ごま・いりの一般成分値を使用します。",
            "06184": "食塩無添加のホールトマト缶を使用。食塩添加品とは異なります。",
            "17012": "食塩の標準値（塩化ナトリウム99%以上の製品）。",
            "02045": "皮つきの可食部を仮定します。",
            "04081": "黄大豆の蒸し大豆の標準値。商品によって食塩相当量が異なります。",
            "17045": "淡色辛みその標準値。実際の商品表示を優先してください。",
            "17027": "固形ブイヨン（乾燥コンソメ）の重量。商品ごとに塩分が異なるため現物表示を優先してください。",
        }
        note = " ".join(filter(None, (assumptions.get(row["number"], ""), row.get("conversion_note", ""))))
        assumption_html = f'<p>{escape(note)}</p>' if note else ""
        sections.append(f'<div class="recipe-reference-item"><p>{escape(row["name"])} {row["grams"].normalize():f}g を使う場合</p>'
                        f'{assumption_html}<dl class="recipe-reference-values">{"".join(cells)}</dl>'
                        f'<small><a href="{escape(row["url"], quote=True)}" rel="noopener">食品番号 {row["number"]}・成分表を確認</a>（照合日 {escape(row["checked"])}）</small></div>')
    return ('<details class="recipe-reference"><summary>一部の食材の栄養参考値</summary>'
            '<p>標準食品の調理前の使用量から計算。購入商品固有の値でも、料理全体の合計でもありません。</p>'
            + coverage + excluded + "".join(sections) +
            f'<small>出典：文部科学省 {VERSION}。調理による変化や未計算の材料は含みません。食塩相当量0は成分表の丸め値です。成分表の括弧付き数値（推定値）も参考値として使用します。</small></details>')
