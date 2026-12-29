# M1 P7 · 出典に基づく B0 の仮定

[English](b0-source-assumption.md)

プロジェクトの責任者は、森林分野の専門レビューを未完了のまま残し、出典で確認した仮定に基づいて作業を続けることを決めました。このフェーズでは仮定を検証し、未確認の点を記録し、仮定に依存する出力をすべて識別できるようにします。

| バッチ | タスク |
| --- | --- |
| 1. 根拠 | 1. `材積` が総量か ha 当たりかを静岡県の収穫表と照合する。2. 環境省の算定方法が森林簿の蓄積に係数をどう適用するか確認する。3. 各資料の利用条件を確認する。 |
| 2. 識別できる処理経路 | 4. 根拠と未確認事項を必須とし、審査者名を受け付けない `source_assumption` の記録を追加する。5. その状態を推定結果と GeoPackage に引き継ぐ。 |
| 3. パイロットと引き継ぎ | 6. パイロットを fetch、prepare、estimate、export の順に実行する。7. 結果を日英両言語で記録する。 |

## 受け入れ条件

- AC1: 各行の総量と ha 当たりの材積を区別し、ハッシュで固定した資料に基づく集計値のみを公開する。
- AC2: 根拠がそろい、未確認事項が 1 件以上ある場合のみ仮定を受け付ける。審査者名または審査日がある記録は拒否する。
- AC3: 推定結果、資料の記録、GeoPackage に仮定であることを表示する。保留中の審査では引き続き処理を停止する。

## テスト項目

[英語版のテスト一覧](b0-source-assumption.md#test-evidence)を参照してください。

## 出典で確認できた範囲

| 確認事項 | 結果 | 状態 |
| --- | --- | --- |
| `材積` は各行の総量か | 総量です。下記の材積の確認を参照してください。静岡県の 2021 年版属性定義書も、森林簿の材積を m³ とし、各行を合計しています。[属性定義書](https://opendata.pref.shizuoka.jp/dataset/8836/resource/63999/%E6%A3%AE%E6%9E%97%E8%A8%88%E7%94%BB%E5%9B%B320210331_%E5%B1%9E%E6%80%A7%E5%AE%9A%E7%BE%A9%E6%9B%B8.pdf#page=1) | 確認済み |
| 係数を森林簿の材積に適用できるか | 環境省のマニュアルは、蓄積を幹材積と定義し、森林簿から取得した蓄積にこの係数を掛けます。値は 2026 年の国家インベントリ文書の表 6-21 と一致します。[マニュアル 5、9、16 ページ](https://policies.env.go.jp/earth/ghg-santeikohyo/files/manual/99_appendix_forest_carbon_changes.pdf#page=9) · [インベントリ文書 6-15 ページ](https://www.env.go.jp/content/000398404.pdf#page=15) | 公的な算定方法が支持 |
| 資料を再利用できるか | 森林簿と計画図は原則として CC BY 4.0 です。環境省のコンテンツには公共データ利用規約（第1.0版）が適用され、同規約は CC BY 4.0 との互換性を明記しています。いずれも出典と加工の表示が必要です。[静岡県の利用規約 第 4 項](https://opendata.pref.shizuoka.jp/privacy.html) · [環境省の利用条件](https://www.env.go.jp/mail.html) · [公共データ利用規約](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0) | 公開された規約が支持 |
| 材積に樹皮を含むか | 静岡県の収穫表について明記した資料は見つかっていません。 | 未確認 |
| どの含水状態の材積か | マニュアルは容積密度を気乾材積当たりの全乾重量と定義しています。森林簿の材積の含水状態を明記した資料は見つかっていません。マニュアルは補正せずに森林簿の蓄積へ適用しており、Titrate も同じ扱いとします。 | 未確認 |

## 材積の確認

`材積` が各行の総量であれば、森林簿の面積に、樹種・林齢・地位に対応する収穫表の m³/ha を掛けた値と一致します。ha 当たりの値であれば、収穫表の値そのものと一致します。対象は育成単層人工林のスギ・ヒノキで、丸めを考慮して許容差を 1 m³ としました。二つの解釈による値の差が 2 m³ を超える行では、両者を区別できます。[収穫表](https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/058/941/shizuokamaster.pdf) · [集計報告](../evidence/tenryu-volume-basis-2024-2025.json)

| 行数 | 2024 | 2025 |
| --- | ---: | ---: |
| 対象 | 169,322 | 169,167 |
| 収穫表に対応する値がない | 253 | 252 |
| 二つの解釈を区別できる | 168,366 | 168,208 |
| うち総量と一致 | 168,366 | 168,208 |
| うち ha 当たりの値と一致 | 0 | 0 |

```sh
uv sync --locked --extra documents
uv run --no-sync python scripts/check-tenryu-volume-basis.py "$stage" "$yield_table_pdf"
```

## パイロットの結果の意味

森林簿の材積は、面積、林齢、地位から計算した値です。静岡県の林業技術センターも同じ説明をしており、実際の森林が収穫表と一致しない例があると述べています。[解説書 2 ページ](https://www.pref.shizuoka.jp/_res/projects/default_project/_page_/001/057/439/kaisetsu.pdf#page=2)

パイロットの 2 林分は、森林簿の面積が変わらず、林齢が 1 年進んでいます。したがって **+0.60154 tC** は収穫表の 1 年分の成長量です。ソフトウェアと単位の確認には使えますが、実際の蓄積変化の根拠にはなりません。森林簿の材積で伐採の推定を検証することもできません。エンジンは以前から、計画資料の時点のデータを B1、B2、ベンチマークの評価から除外しています。

森林簿の面積と計画図上の面積にも差があります。総材積の処理では、森林簿の総量を計画図のポリゴンにそのまま割り当てます。

## パイロットの実行

[仮定の記録](../../configs/assumptions/tenryu-b0-source-assumption.json)は、候補ファイルと係数ファイルのハッシュで固定しています。ローカルの保留中の審査記録は変更していません。

```sh
pilot=runs/tenryu-audit/pilot-2024-2025
handoff="$pilot/b0-source-assumption"
uv run --no-sync python -m forestcarbon.tenryu_baseline prepare \
  --candidate "$pilot/candidate.json" --factors configs/factors/moe-table3-candidate.json \
  --review configs/assumptions/tenryu-b0-source-assumption.json --output "$handoff"
uv run --no-sync titrate fetch "$handoff/run.json" --import-dir "$handoff"
uv run --no-sync titrate prepare "$handoff/run.json"
uv run --no-sync titrate estimate "$handoff/run.json"
uv run --no-sync titrate export "$handoff/run.json" --output "$handoff/estimates.gpkg"
```

2026-12-29 の実行結果は、0.72011 ha で 33.78989 → 34.39143 tC でした。以前の暫定計算と一致します。GeoPackage の 2 行には `source_assumption` が記録されています。

## 仮定を置き換える条件

森林分野の専門家が審査を完了したとき、または仮定と矛盾する資料が見つかったときに置き換えます。最初の伐採ベンチマークには、観測に基づく伐採前後の蓄積が引き続き必要です。[B0 の審査手順](../tenryu-b0.ja.md) · [参照データの適格性確認](reference-qualification.ja.md)
