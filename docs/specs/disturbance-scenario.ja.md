# M2 P2 · 光学かく乱シナリオ

[English](disturbance-scenario.md)

製品仕様（14、22 ページ）の B1 実験用比較モデルを実装します。NBR 候補ラスターと B0 の期首炭素量を使い、同じ有効範囲で条件付きの変化量を計算します。既存の独立評価機能で B0 と比較できます。

| バッチ | タスク |
| --- | --- |
| 1. 入力とモデルの仕様 | 1. 残存率と均一密度の仮定を定義する。2. 森林簿由来の入力の来歴、候補ラスターの利用権、チェックサム、CRS、観測期間を検証する。 |
| 2. シナリオ計算 | 3. 画素と対象範囲を交差させ、有効面積と候補面積を測る。4. 符号付き変化量を算出し、日付や面積が不適合なら推定を見送る。5. 入力ハッシュ、残存率、ソフトウェアの識別情報を再実行可能な推定ファイルに記録する。 |
| 3. 評価 | 6. 既知解で B0 と比較し、入力拒否と推定見送りを検証する。7. 日英の使用手順と残りの検証要件を記録する。 |

## 受け入れ条件

- AC1: B0 の推定ファイル、利用が許可されチェックサムで固定された候補 GeoTIFF、互換性のある投影グリッド、時間順の光学観測期間、および 0 以上 1 以下の有限な残存率を要求する。
- AC2: B0 の共通有効範囲と正確な画素交差面積を用い、光学観測の全域で有効データを要求する。条件付きの符号付き変化量を出力し、イベント種別は不明とする。欠損範囲や不適合な日付は `no_estimate` とする。
- AC3: 同一環境でバイト単位の再現性を確認する。入力のハッシュと残存率を記録し、既存の評価機能で同じ独立した合成前後ペアに対して B0 と B1 を比較する。

## テスト項目

[英語版のテスト一覧](disturbance-scenario.md#test-evidence)を参照してください。

## シナリオと実行方法

各林分の B0 共通有効範囲内で、期首炭素量が均一に分布すると仮定します。候補画素の外では炭素量の変化をゼロとし、候補範囲には期首炭素量のうち指定した割合 `r` が残ると仮定します。候補面積割合を `f` とすると、`ΔC = −C0 × f × (1 − r)`、`C1 = C0 + ΔC` です。残存率はシナリオの入力です。B0 の期末炭素量はこの計算に使いません。B1 では成長、伐採種別、不確実性を推定しません。

ローカルの B0 推定ファイル、`screen-optical` が生成した自己完結型ラスター、候補ファイルのバージョン 1 ソース情報を指定します。利用権は `synthetic` またはレビュー済みの `approved`、利用目的は `baseline` とし、コンポジット、マスク、スクリーニングの来歴を記録してください。GeoTIFF は北が上で、B0 の対象範囲と同じメートル単位の CRS を使います。2 つの光学観測期間は、各林分の B0 観測期間内に収めます。有効範囲内に欠損値またはラスター範囲外の部分があれば推定を見送ります。計画資料の基準日についても、`--allow-planning-dates` を指定しない限り推定を見送ります。指定した場合も計画資料に基づくことを示す表示が残り、評価処理は採点を拒否します。[天竜の実データによる伐採推定](harvest-estimate.ja.md)でこの指定を使っています。出力には B0 の対象範囲と、B1 で推定を見送った理由が残ります。

```sh
uv sync --extra optical
uv run --no-sync titrate estimate-disturbance --inventory b0.json \
  --candidate candidates.tif --candidate-source candidate-source.json \
  --remaining-fraction 0.25 --output b1.json
uv run --no-sync titrate evaluate --reference qualified-pairs.json \
  --reference-source paired-source.json --estimate b0.json --estimate b1.json \
  --output comparison.json
uv run --no-sync python -m pytest -q tests/test_disturbance.py
```

`0.25` は合成テスト用の残存率です。実データに用いる残存率とその根拠は評価計画に記載してください。合成ケースでは 2 ha のうち候補面積が 45%、期首炭素量が 180 tC で、変化量は `−60.75 tC`、期末炭素量は `119.25 tC` です。評価では両モデルに同じ 2 ha と同一の観測期間を使用します。

CPU 上で既存の Python、NumPy、Rasterio/GDAL、Shapely を使用します。Rasterio が読み込み範囲を画素窓に限定し、Shapely が部分画素の交差面積を計算します。[Rasterio の読み込み窓](https://rasterio.readthedocs.io/en/stable/api/rasterio.features.html#rasterio.features.geometry_window) · [USGS の NBR 資料](https://www.usgs.gov/landsat-missions/landsat-normalized-burn-ratio)

## 今後必要な科学的根拠

天竜の実データには適格な観測日、固定した光学入力、残存率の独立した根拠が必要です。実際の損失推定精度には独立した前後の炭素量が必要です。全国比較の B2 は別の作業項目です。森林総合研究所の資料は 2021 年までの 30 m 地上部バイオマス年次マップを提供しており、対応する過去の対象期間と来歴の確認が必要です。[森林総合研究所のソース情報](https://zenodo.org/records/18608780)
