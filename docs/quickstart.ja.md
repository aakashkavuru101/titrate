# オフラインベースラインの実行

[English](quickstart.md)

Titrate は森林簿の材積を使う決定論的ベースライン B0 を実行します。同梱データは
合成例です。計算と GIS 出力を確認できますが、天竜の実際の伐採を推定した結果ではありません。

## インストールと実行

Python 3.12 と uv を使います。オフラインで実行する前に依存関係をインストールします。

```sh
uv sync
uv run --no-sync titrate --help
uv run --no-sync titrate fetch fixtures/synthetic/run.json --workspace runs/demo --import-dir fixtures/synthetic
uv run --no-sync titrate prepare fixtures/synthetic/run.json --workspace runs/demo
uv run --no-sync titrate estimate fixtures/synthetic/run.json --workspace runs/demo
uv run --no-sync titrate export fixtures/synthetic/run.json --workspace runs/demo --output runs/demo/estimates.gpkg
uv run --no-sync python -m pytest -q
```

Apple Silicon の macOS では、`uv venv --python 3.12`、`uv pip sync requirements-macos-arm64.txt`、
`uv pip install --no-deps -e .` で検証済みの依存バージョンを再現できます。
その場合は `.venv/bin/titrate` と `.venv/bin/python` を使います。必要なパッケージがキャッシュ済みなら
pip コマンドに `--offline` を加えられます。
`uv.lock` は Apple Silicon の macOS と Linux x86-64 に対応し、`uv sync --locked` で同じ依存関係をインストールできます。

QGIS で `runs/demo/estimates.gpkg` を開きます。`estimates` レイヤーは林分の範囲、
`common_support` は両時点の計算に使った共通有効範囲です。`stand-a` の 2 ha では
180 → 30 tC、変化量は **−150 tC**、CO₂ 質量換算では **−550 tCO₂** です。
`stand-b` は後時点の材積が欠測なので `no_estimate` となり、蓄積量は null です。
来歴は `estimate.json`、処理の記録は `events.jsonl` にあります。
材積の変化だけでは伐採を確認できないため、イベントは `unknown` で、区間推定値は null です。

キャッシュの破損や欠落があれば入力検証で停止します。確認済みの資料を使って
`fetch` を再実行します。入力やエンジンを変更した場合は新しい作業領域を用います。
GeoPackage の再出力は新しいファイル名を指定します。

## 審査済みデータの入力

[合成データの設定例](../fixtures/synthetic/run.json)と[マニフェスト](../fixtures/synthetic/sources.json)を参照します。

- 各時点に日付、座標参照系、林分ポリゴンを指定します。両時点で同じ分析林分に属する
  区画には同じ `stand_uid` を使い、各時点の元レコード ID は一意とします。
  分割・統合はコード表と位置から確認し、対応が不確かな林分の比較を保留します。
- `m3_total` は区画全体における構成要素の材積、`m3_per_ha` は区画全体の面積当たりへの
  寄与です。樹種が占める部分面積を分母とする材積密度は、入力前に基準をそろえます。
- 実データには、審査根拠のある `approved` と `baseline` の利用権を記録し、
  設定と係数の `synthetic` を false にします。原本から正規化までの来歴を保存し、
  審査済み係数を使用します。
- 森林簿の行数・重複キー・空欄の集計は
  `titrate audit-register REGISTRY.csv --encoding ENCODING --key COLUMN --field COLUMN`
  を使用します。文字コードと列名を資料やファイルで確認し、複合キーは `--key` を繰り返します。
  樹種コードやレコードの単位は別途確認します。
- 独立した参照データを審査したら `titrate evaluate --help` を参照します。
  参照 JSON と、ハッシュおよび `benchmark` の権利を記録した資料情報を指定します。
  参照ペアにはグループ、分割、根拠、観測日、ポリゴン、両時点の蓄積量を含めます。
  比較する推定ファイルは最初にベースラインを指定します。同じ日付・共通範囲で比較し、
  誤差、除外理由、範囲、改善量の実験的なブートストラップ区間を出力します。
  科学的妥当性と最終的な精度の主張は別途審査します。

静岡県の原本を直接変換するアダプターは未実装です。
[調査の進捗](research-status.ja.md)に実データの使用前に必要な確認を記載しています。

## 光学画像による変化候補の試行

`uv sync --extra optical` で追加依存をインストールし、
`titrate screen-optical --before BEFORE.tif --after AFTER.tif --threshold LOSS --output CANDIDATES.tif`
を実行します。同じ投影、グリッド、範囲の季節コンポジットを入力し、バンドを
`nir`、`swir2`、`valid` の順で指定します。最初の 2 バンドは反射率に換算した値です。
第 3 バンドは雲、影などを事前に処理した後の有効画素を 1、除外画素を 0 とします。
メタデータに ISO 形式の `observation_start` と `observation_end` を設定し、二つの観測期間は
重ならないようにします。

出力 COG には NBR の低下量と変化候補を格納します。両時点で有効な範囲外は欠測扱いです。
入力ハッシュと使用した閾値をメタデータに記録します。閾値と季節の組み合わせは評価仕様で
定めます。このコマンドは前処理済みの画像を対象とし、画像取得、雲のマスク作成、伐採の
確定、炭素の推定は行いません。

チェックサムで固定した前処理済みの観測からローカルで季節別の入力を生成するには、
[光学コンポジットの手順](specs/seasonal-optical.ja.md)を参照してください。

候補ラスターと B0 推定から条件付きの B1 炭素シナリオを計算するには、
[光学かく乱シナリオ](specs/disturbance-scenario.ja.md)を参照してください。

過去の観測年が一致する場合は、[年次炭素蓄積量の比較](specs/annual-stock-comparator.ja.md)で
B0 とローカルのバイオマスマップ 2 枚を比較できます。

参照データの適格性を記録したり、前後ペアの評価に B2 報告を添付したりするには、
[ベンチマークの実行準備](specs/benchmark-readiness.ja.md)を参照してください。

レビュー済みの参照ファイルは、[適格なペアを固定](specs/reference-qualification.ja.md)してから
ベンチマークに適用できます。

レビュー用の PDF 原文抽出については、[PDF 原文根拠の試行](specs/document-evidence.ja.md)を
参照してください。
