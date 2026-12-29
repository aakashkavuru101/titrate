# M2 P1 · 季節別の光学コンポジット

[English](seasonal-optical.md)

製品仕様 P1-01 のローカル合成工程を実装します。既存の NBR スクリーニング向けに、来歴を追跡できる季節別入力を作成します。

| バッチ | タスク |
| --- | --- |
| 1. 観測入力の仕様 | 1. Sentinel-2 のバンド、品質情報、反射率の仕様を一次資料で確認する。2. 既存のソースマニフェストを使い、ローカル観測の利用権、日付、チェックサムを検証する。 |
| 2. 合成処理 | 3. 共通の投影グリッドと復号済みラスターの形式を確認する。4. 両バンドで有効な観測を窓単位で集計し、最低観測数とバンド別中央値を適用する。5. 観測期間、マニフェスト、利用可能な画素数のメタデータ付き Cloud Optimized GeoTIFF を出力する。 |
| 3. 検証と運用 | 6. 既知解による前後比較を実行し、拒否条件と有効画素ゼロの処理をテストする。7. 日英の運用手順と今後必要な現地の根拠を記録する。 |

## 受け入れ条件

- AC1: 利用が許可され、チェックサムで固定された自己完結型のローカル GeoTIFF を要求する。観測日は対象期間内の 1 日につき 1 件とし、同じメートル単位の投影グリッドを使う。未承認の入力、改変、観測日の重複、グリッドの不一致、未復号の反射率、外部マスクを拒否する。
- AC2: 反射率の両バンドに同じ有効観測マスクを適用する。最低観測数を満たす画素でバンド別の中央値を算出する。全観測が雲などで無効な場合は、欠損値を維持し、有効画素数 0 を記録する。
- AC3: 同じ環境とマニフェストで再実行したときに、同一の COG を生成する。対象期間、最初と最後の観測日、対象画素数、マニフェストのチェックサムを記録する。時系列順の 2 つの合成画像を既存の NBR スクリーニングに渡し、既知の差分と候補画素を得る。

## テスト項目

[英語版のテスト一覧](seasonal-optical.md#test-evidence)を参照してください。

## 入力と実行手順

Python 3.12 と既存の optical オプション（NumPy、Rasterio/GDAL）を使います。オフライン作業の前に依存関係をインストールしてください。[合成データのソースマニフェスト](../../fixtures/synthetic/sources.json)と同じバージョン 1 の JSON 形式で、合成する観測をすべて列挙します。観測日ごとに入力を 1 件とし、`acquisition_start` と `acquisition_end` に同じ日付を設定します。用途 `allowed_uses` に `baseline` を含め、利用権を `synthetic` またはレビュー済みの `approved` に統一します。元の製品 ID、バンド対応、マスクとグリッド整合の手順を来歴に記録し、正規化済み GeoTIFF の `sha256` を指定します。

観測ファイルはメートル単位の投影 CRS を持ち、`nir`、`swir2`、`valid` の順に 3 バンドを格納します。先頭の 2 バンドは復号済み反射率です。第 3 バンドは前処理で有効とした画素を 1、除外した画素を 0 とします。合成では既存の NBR スクリーニングと同じ基準を用い、欠損値、非有限値、負の反射率、2 バンドの合計がゼロの画素も除外します。前後の期間で同じグリッド、センサーまたは文書化した調整手順、品質基準を用いてください。

```sh
uv sync --extra optical
uv run --no-sync titrate compose-optical --manifest before-scenes.json \
  --input-dir observations --start 2024-07-01 --end 2024-07-31 \
  --min-observations 2 --output before.tif
uv run --no-sync titrate compose-optical --manifest after-scenes.json \
  --input-dir observations --start 2025-07-01 --end 2025-07-31 \
  --min-observations 2 --output after.tif
uv run --no-sync titrate screen-optical --before before.tif --after after.tif \
  --threshold 0.3 --output candidates.tif
uv run --no-sync python -m pytest -q tests/test_optical.py tests/test_optical_composite.py
```

日付、最低観測数 2、NBR 閾値は例です。運用値は評価計画で決定します。COG は 3 バンドの形式を保ち、最低観測数を満たさない画素は `valid=0`、反射率は欠損値とします。指定期間、最初と最後の観測日、マニフェストのハッシュ、入力件数、合成データの区分、有効画素数と全画素数を記録します。マニフェストを各合成画像と一緒に保管してください。スクリーニング結果は各合成画像をチェックサムで参照します。

## 製品資料と実データの要件

Sentinel-2 Level-2A には 20 m の B8A、B12、およびシーン分類レイヤーが含まれます。製品のメタデータにはバンド別の放射量オフセットと量子化値が記載されています。合成の前に、各製品のメタデータを使って反射率を復号し、雲、影などの品質マスクを文書化して適用します。この工程では、前処理済みの観測をローカルで読み込みます。[Copernicus Sentinel-2 製品](https://sentiwiki.copernicus.eu/web/s2-products) · [GDAL の Cloud Optimized GeoTIFF ドライバー](https://gdal.org/en/stable/drivers/raster/cog.html)

既知解テストでは結果の再現性を確認し、共通して有効な 2 画素について NBR 差分 1.0 と 0.0 を得ました。天竜の実データを扱うには、対象季節の画像の固定、マスクと季節条件のレビュー、有効画素の監査が必要です。伐採による損失の精度評価には、独立した前後の参照データの適格性確認が引き続き必要です。
