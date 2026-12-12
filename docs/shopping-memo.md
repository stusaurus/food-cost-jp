# 店頭で見返せる買い足しメモ

保存した料理・1週間の献立で集計した材料を、買い物アプリやメモに貼れる短いテキストにしました。手持ちを入力したものは差分だけ、足りるものは掲載せず、手持ちが不明なもの・適量などは別見出しに分けます。同じ食材・単位・区分だけを合算する元のルールを使用し、在庫・人数・曜日をコピー操作で変更しません。コピーできない環境ではテキストを選択するところまで。クリップボード操作はユーザーが押した時だけです。

検証: 固定スナップショットで `python scripts/render_snapshot.py`、`python scripts/validate_generated_site.py site`、Chromium・WebKit 各320・390・1440pxで `node repo/scripts/check_shopping_memo_browser.cjs`。Chromiumで実クリップボード、WebKitで失敗時の選択を確認。1,000品、価格、既存購入導線、サイトマップには変更なし。Draft #113のみ。
