# クワベーの規格と価格：3画面の再発防止

2026-12-08に[トップ](https://stusaurus.github.io/food-cost-jp/)、[米の比較](https://stusaurus.github.io/food-cost-jp/categories/rice/)、[米10kg比較](https://stusaurus.github.io/food-cost-jp/guides/rice-10kg-cost/)の現表示を確認。同じ10kg・2,621円の表示が残る。[公開データ](https://stusaurus.github.io/food-cost-jp/data/products.json)中の掲載IDは `kuwabe:10000216`。この行の同じリンクにパソコン用の `/kuwabe/10000194/` と携帯用の `/kuwabe/i/10000216/` が入っている。別々の固定規格商品とみなす根拠ではない。

[店舗の商品ページ](https://item.rakuten.co.jp/kuwabe/10000194/)で12月5日に確認済みの5kg・2,621円、10kg・4,632円は、今回の再取得価格ではない。本番の新しい取得日時も当該価格と規格の一致を証明しない。この環境では認証情報がないため楽天の実APIを再取得していない。現時点で、確認できていないAPIの価格を5kg・10kgのいずれにも転記しない。

Draftの共通入力段階で米の厳密な掲載ID `kuwabe:10000216` だけを保留する。名称が短くなって規格の併記が消えても自動復活させない。米の3画面と構造化出力へ流さず、公開用の価格履歴からもこのキーを外す。元の保存履歴は書き換えない。ほかの店舗・商品・量区分は従来通り。再掲載はAPIのitemCode・商品URL・価格が、店舗で選ぶ固定規格を示すことの確認から。2,621円と4,632円は検証用に使うだけ。

PR #113はDraftのまま。独立公開の確認が取れていないため、マージ・本番公開・アフィリエイト条件の変更なし。
