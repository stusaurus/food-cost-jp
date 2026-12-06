# 食品コスパ比較 2.0：196→204レシピ
- 起点: Draft #113 5cdcbd8c442a66ced58475465f37e5a6ef90f4df。main・本番は変更しない。
- 8カテゴリ各1品。レタス包みごはん、おこげピラフ、レモンかき玉スパゲッティ、じゃがいものカレー詰め二度焼き、焼きオートミール、洋梨の蒸し煮、甘辛炒め麺、白いんげん豆のつぶし和え。
- 分量・工程・対象食材を対照。同じ商品の参照履歴と既存196品×6人前の表示を固定データで確認。新規の料理全体の栄養値・根拠のない値引き・配送予定は追加しない。
- 2026-12-04 原典: [家庭での食中毒予防・加熱](https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/shokuhin/syokuchu/01_00008.html)、[卵の加熱](https://www.mhlw.go.jp/houdou_kouhou/kouhou_shuppan/magazine/2018/dl/1808_06.pdf#page=1)、[加熱済み米の保存](https://www.maff.go.jp/j/syouan/seisaku/foodpoisoning/f_encyclopedia/bacillus.cereus.html)、[じゃがいもの芽・緑化](https://www.maff.go.jp/j/heya/sodan/1802/01.html)。調理・試食は未実施。
- Python 232件、静的35ページ、Chromium／WebKit各320・390・1440px、両エンジンのJavaScriptなしのレシピ閲覧、保存、人数変更、購入先リンク形式、読み込み失敗後の復帰を確認。ライブ価格・決済は未検証。
- 次は300品に向け、重複しない調理法とシーンを充実させる。購入時の表示と栄養確認ルールは維持。
