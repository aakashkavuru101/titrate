# 天竜サンプル監査

[English](tenryu-sample-audit.md)

## 公開サイトで確認した資料

| 時点 | 天竜の公開資料 | 公開ページの更新日 |
| --- | --- | --- |
| 2024-03-31 | 森林簿 CSV（表示上 47 MB）、別ファイルのコード表 DOCX、森林計画図 ZIP（32.8 MB）。 | 森林簿 2025-03-10、計画図 2024-12-26。 |
| 2025-03-31 | 森林簿 XLSX（58.7 MB）、別ファイルのコード表 DOCX、森林計画図 ZIP（30.2 MB）。 | 両方 2025-08-19。 |

日付は資料の基準日と公開ページの更新日です。各林分の実測日や現地の変化を示すものでは
ありません。計画図には平面直角座標系第 VIII 系の記載があり、原本の測地基準系を別途確認します。
2025 年版が公開するコード表のファイル名には「R6」が含まれます。両年度のコード表のハッシュと
適用範囲を比較してから定義を使用します。
[2024 年度森林簿](https://opendata.pref.shizuoka.jp/dataset/11738.html) ·
[2024 年度計画図](https://opendata.pref.shizuoka.jp/dataset/11739.html) ·
[2025 年度森林簿](https://opendata.pref.shizuoka.jp/dataset/12530.html) ·
[2025 年度計画図](https://opendata.pref.shizuoka.jp/dataset/12528.html)

対象資料には CC BY の表示があります。県の利用規約第 4 節は、注記のある場合を除き CC BY
4.0 を示し、改変した場合の表示も求めています。資料名、発行者、ライセンス、出典 URL、改変
内容を記録し、取得後に資料固有の注記や第三者の権利を確認します。取得スクリプトは監査用の
ハッシュを記録します。モデル入力や学習での利用承認は別途行います。
[県の利用規約](https://opendata.pref.shizuoka.jp/privacy.html) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.ja)

## 原本の取得と監査

静岡県のサイトへ接続できるターミナルで、チェックアウトのルートから実行します。

```sh
stage=$(sh scripts/stage-tenryu-sample.sh)
(cd "$stage" && shasum -a 256 -c SHA256SUMS)
unzip -l "$stage/plan-2024.zip"
unzip -l "$stage/plan-2025.zip"
```

コード表と実際のヘッダーを確認し、文字コード、シート、ヘッダー行、キー列、樹種・林齢・
面積・材積の列を記録します。確認した値を環境変数に設定して実行します。

```sh
titrate audit-register "$stage/register-2024.csv" --encoding "$encoding_2024" --key "$key_2024"
titrate audit-register "$stage/register-2025.xlsx" --sheet "$sheet_2025" \
  --header-row "$header_2025" --key "$key_2025"
```

XLSX 監査は数値キーと文字列キーを区別し、集計結果にキー値を出力しません。指定列に数式や
Excel エラーのある行は別に集計します。複合キーには `--key` を繰り返し、空欄の集計には
`--field` を指定します。件数とハッシュを記録し、原本は Git 管理外の `runs/` に保存します。
正規化に進む前に、単位、行の単位、年度間の林分の対応、共通範囲を確認します。

## 候補係数の検算

[候補係数表](../configs/factors/moe-table3-candidate.json)は環境省マニュアル表 3 のスギ・ヒノキの
容積密度、バイオマス拡大係数、炭素含有率を記録しています。齢級は 20 年生以下と 21 年生以上で、
後者に上限を設定しません。適合する幹材積 100 m³ の例では、地上部炭素は、スギが 24.8217、
19.4463 tC、ヒノキは 32.4105、25.9284 tC です。Titrate の地上部計算では幹材積、容積密度、
地上部の拡大係数、炭素含有率を掛けます。根の比率は含めません。材積が一定でも齢級の境界に
よって推定値が変わります。実データでの使用前に材積定義との整合性、科学的な適用範囲、利用
条件を審査します。[環境省マニュアル 16 ページ、表 3](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=16)

**未確認事項**　このセッションでは Web ツールで公開ページを確認できましたが、ダウンロード
時に静岡県のホストを名前解決できませんでした。原本のハッシュ、森林簿の実際の件数、形状の
結合結果、実データ用の係数の承認は未確認です。
