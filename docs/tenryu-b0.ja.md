# 天竜 B0 の審査と実行

[English](tenryu-b0.md)

2024・2025 年の資料は計画資料の時点を表します。パイロットでは形状が変わっていない
二つのポリゴンを比較します。JSON と GeoPackage に `planning_snapshot` を記録し、
マニフェストに資料時点を保存します。実測日には値を設定しません。

## 作業上の仮定

森林分野の専門レビューは未完了のままとします。完了するまでは、[出典に基づく仮定](specs/b0-source-assumption.ja.md)を使います。森林簿の材積を各行の総量（m³）とみなし、環境省の係数を適用します。出力には `review_status: source_assumption` を記録します。**年度間の差は収穫表に基づく成長量であり、観測した変化ではありません。**

## 出典で確認できた内容

| 確認事項 | 根拠 |
| --- | --- |
| `材積` は総量か密度か | 2024・2025 年に同梱されたコード表には `材積` の項目はありますが、材積基準の明記がありません。公開されている森林簿の値から単位を確認できました。材積は、森林簿の面積に収穫表の ha 当たり材積を掛けた値と一致します。静岡県の 2021 年版属性定義書は計画図の材積項目を m³ としていますが、実際には [ha 当たりの値](specs/harvest-estimate.ja.md#計画図の材積は総量ではない)が入っています。 [材積の確認](specs/b0-source-assumption.ja.md#材積の確認) · [静岡県属性定義書](https://opendata.pref.shizuoka.jp/dataset/8836/resource/63999/%E6%A3%AE%E6%9E%97%E8%A8%88%E7%94%BB%E5%9B%B320210331_%E5%B1%9E%E6%80%A7%E5%AE%9A%E7%BE%A9%E6%9B%B8.pdf#page=1) |
| 係数とは何を換算するか | 環境省の表には、樹種別・齢級別の地上部への拡大係数と、容積当たりの乾燥重量が示されています。材積基準は `気乾材積` と記載されています。国の算定方法でも値と齢級を確認できます。Titrate は地上部の係数を使います。 [環境省マニュアル表 3](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=16) · [国の算定方法](https://www.env.go.jp/content/000398404.pdf#page=14) |
| 年度差から何が分かるか | 県は森林簿を毎年更新し、間接調査法などで作成しています。スギ・ヒノキ人工林の材積は収穫表に従うため、面積が変わらない林分では 1 年分の成長量がモデル上で加算されます。差には台帳の改訂も含まれ得ます。施業の特定には別の根拠が必要です。 [静岡県の利用上の注意](https://fcloud.pref.shizuoka.jp/info/Ryuuiten.html) |

審査では、2024・2025 年の公開版の `材積` が各行の立木幹材積の総量か、どの容積基準
（含水状態、樹皮込みか否か）で記録されているか、その定義が候補の容積密度係数と適合するかを
確認します。入力と係数の利用条件・表示も記録します。材積を変更のない計画図ポリゴン全体に
対応付けられるかを確認します。総材積の場合は共通範囲全体の値を維持し、密度の場合は
ポリゴンの面積を用います。

## ローカル審査と実行

実データの保留中の審査テンプレートは、Git 管理外の
`runs/tenryu-audit/pilot-2024-2025/` にあります。同じ形式のひな形は以下で表示します。

```sh
pilot=runs/tenryu-audit/pilot-2024-2025
factors=configs/factors/moe-table3-candidate.json
uv run --no-sync python -m forestcarbon.tenryu_baseline review-template \
  --candidate "$pilot/candidate.json" --factors "$factors"
```

審査記録に審査者・日付、材積基準と根拠、係数の適用範囲とライセンス、ローカルでの利用条件を
含めます。入力のハッシュで対象ファイルを固定します。審査記録と林分別データはローカルに保存します。

審査完了後に実行します。

```sh
handoff="$pilot/b0-handoff"
uv run --no-sync python -m forestcarbon.tenryu_baseline prepare \
  --candidate "$pilot/candidate.json" --factors "$factors" \
  --review "$pilot/volume-and-coefficients-review.json" --output "$handoff"
uv run --no-sync titrate fetch "$handoff/run.json" --import-dir "$handoff"
uv run --no-sync titrate prepare "$handoff/run.json"
uv run --no-sync titrate estimate "$handoff/run.json"
uv run --no-sync titrate export "$handoff/run.json" --output "$handoff/estimates.gpkg"
```

入力とマニフェストを新規ディレクトリへ保存した後に `run.json` を作成します。
両時点の日付区分をそろえます。実験用比較は同じ地図上の範囲を対象とし、原因は未特定として
扱います。GeoPackage はローカル審査に使用します。伐採損失の検証には独立した前後観測が必要です。

## 進捗

実データに保留の審査を適用し、正規化ディレクトリの作成前に停止することを確認しました。
合成データでは符号付き変化量と日付区分を持つ GeoPackage を検証しました。審査済み経路での実データ処理は公開版の定義について森林分野の審査後に実行します。

## 審査前の暫定シナリオ

次のコマンドでは、選定した二つの林分について、材積基準を明示して実装確認用の暫定結果を
再現します。候補、係数、保留中の審査記録のハッシュを照合します。

```sh
pilot=runs/tenryu-audit/pilot-2024-2025
uv run --no-sync python -m forestcarbon.tenryu_baseline scenario \
  --candidate "$pilot/candidate.json" --factors configs/factors/moe-table3-candidate.json \
  --review "$pilot/volume-and-coefficients-review.json" --assume-volume-basis m3_total \
  --output "$pilot/b0-cli-scenario"
```

再実行時は新しい出力ディレクトリを指定します。`scenario.json` と `scenario.gpkg` には
`provisional_assumption` と計画資料の日付区分を記録します。JSON には係数の適合を仮定した
旨、チェックサム、審査状態が残ります。審査済み入力の作成には、上記の専用手順を使用します。
実データの再実行で JSON が一致し、GeoPackage を読み戻した結果も既存のローカル実行と一致しました。
