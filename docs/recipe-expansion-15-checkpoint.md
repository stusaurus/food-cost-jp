# 食品コスパ比較 2.0：212→220レシピ
- Draft #113 の c3817bd3bfcabc722ba7da0ec4253ae2f81a3228 を起点に、8カテゴリへ各1品。パックご飯の焼きライスコロッケ、炒り米を使う鶏ラープ風、ビーツと白いんげんを乳化させるスパゲッティ、豆腐の蒸し餃子とカレー、干しあんずのフラップジャック、デカフェでしっとり層を作るオレンジのグラス、焼きコーンの味噌バター袋麺、のり巻きじゃがいももち。材料の置き換えだけにせず、各品を3工程で記載。
- 2026-12-04確認：[厚労省・家庭の食中毒予防](https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/shokuhin/syokuchu/01_00008.html)、[厚労省・鶏肉の加熱](https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/shokuhin/syokuchu/campylobacterqa.html)、[農水省・じゃがいもの芽や緑色の部分を取り除く理由](https://www.maff.go.jp/j/syouan/seisaku/foodpoisoning/naturaltoxin/potato.html)。理論と原典によるレビューで、実調理・試食・決済は実施していない。
- 既存212品の表示と1〜6人前の換算1,272通り、固定の商品・価格履歴のバイト一致を確認。栄養原簿を増補せず、新8品は確認できない全体の栄養を表示しない。配達日は約束せず、「届いたら作る」の方針を維持。
- Python 234件、生成サイト35ページ。Chromium・WebKitの320/390/1440pxとJavaScriptなしで閲覧・導線を確認。ライスコロッケは人数を3人に変えたチーズ96gとスマホでの工程表示を確認。固定スナップショットは圧縮HTML約151→156KB、回線の所要時間ではない。
- 次回も300品まで異なる手法を優先し、栄養と価格の出典基準を維持。Draftを保持し、本番は変更しない。
