# 炭素エンジンの可観測性と科学的 MLOps

[English](observability.md)

2026-12-29 の技術補遺と構成図を開発計画に反映します。PDF と SVG はローカルの参照資料です。
図はコンポーネントの関係を示し、実行順序と責務は PDF の統合仕様に従います。

## エンジンの責務

ローカル CLI が入力検証、炭素計算、決定論的な成果物の出力を担当します。追跡・ワークフロー
ツールは結果を参照し、承認済みの処理を実行できます。エージェント、コレクター、追跡サーバー、
エクスポーターがなくても CLI をオフラインで実行できることを維持します。公開と学習には、
独立した前後参照データ、入力データと係数の審査が引き続き必要です。

現在の Titrate は `events.jsonl` の処理イベント、内容を識別できる入力マニフェスト、実験用
推定結果、評価報告を出力します。実装の識別にはコードのハッシュを記録しています。
Git コミットを確認できる場合は、統合時に記録を関連付けます。任意の CLI トレースとローカル MLflow 評価追跡を実装しました。外部への転送とエージェントはこのフェーズの対象外です。

## 導入順序

| 段階 | 構成 | 受入時の確認 |
| --- | --- | --- |
| ベースラインの計測 | **OpenTelemetry** で取得、準備、空間処理、推定の境界を計測し、オフラインでもローカルのイベントを利用します。 | 処理結果とエラーを関連付けられます。計測の有無で決定論的結果が変わらず、エクスポーターの停止時も CLI を実行できます。 [Python 計測](https://opentelemetry.io/docs/languages/python/instrumentation/) |
| 最初の科学的な比較実験 | **MLflow** で指標、パラメーター、成果物の来歴、将来のモデル登録を管理します。ローカル SQLite と作業領域の成果物から始めます。 | 固定したマニフェストと手法で再現し、報告と成果物のハッシュ、独立評価の分割と指標を記録します。 [MLflow バックエンド](https://mlflow.org/docs/latest/self-hosting/architecture/backend-store/) |
| 決定論的ベースラインの後 | **LangGraph** で承認済みの処理、チェックポイント、回数を制限した再試行を扱います。文書処理で必要な場合は **LangChain** のアダプターを検討します。 | 中断時に同じ承認済み処理を再開するか、明示的に失敗を返します。エージェントによるデータ・モデルの承認、係数の変更、測定値の生成、無断の入力差し替えを防ぎます。 [LangGraph の永続化](https://docs.langchain.com/oss/python/langgraph/persistence) |
| エージェント評価 | ワークフローができた段階で **Langfuse** を自己ホストし、利用を許可された入力で評価します。 | プロンプトの版、ツール結果、見送り、復旧を確認できます。記録時に情報を選別し、重複するスパンの出力を避けます。使用版と依存関係のライセンスを確認します。 [Langfuse の自己ホスト](https://langfuse.com/self-hosting) |
| 運用 | 明確な運用上の用途がある場合に **Prometheus**、**Grafana**、**Jaeger** を検討します。 | 固定した配布版で保持期間、オフライン動作、転送障害、データへのアクセス制御を確認します。 |

## 相関と根拠

- Titrate の実行 ID、入力マニフェストのハッシュ、モデルの版、コードの識別情報を関連付けます。
  トレースを利用する場合はトレース ID を加え、実行を再現するためのローカルの根拠を保持します。
- 科学指標は科学的な実行記録へ、エージェント指標はエージェント評価へ記録します。
  処理時間、失敗、再試行、資源使用量は運用指標として扱います。
- 大きな成果物は別に保管し、チェックサムと参照先を記録します。転送データに林分識別子、
  座標、森林簿の原本行、認証情報、制限された文書を含めません。転送は明示的な設定がある場合に限ります。
- 各統合をフェーズの仕様、バッチ・タスク件数、検証結果、PR で管理します。公開前に使用版と
  間接依存関係のライセンスを確認します。

## ローカル資料の版

| ファイル | SHA-256 |
| --- | --- |
| `carbon_engine_observability.pdf` | `170a01227bd5e26407292609bd6590a2c176403d7586332b38c46c66e03e4502` |
| `carbon_engine_architecture.svg` | `150284650549f2c3168256d4814efbdd1c1de1c8fd7b025568d503e84b906512` |

## 合成データの評価を実行する

任意の依存関係をインストールできるチェックアウトから実行します。

```sh
uv sync --extra telemetry --extra tracking
uv run --no-sync titrate fetch fixtures/synthetic/run.json --workspace runs/observability-demo \
  --import-dir fixtures/synthetic --trace
uv run --no-sync titrate prepare fixtures/synthetic/run.json --workspace runs/observability-demo --trace
uv run --no-sync titrate estimate fixtures/synthetic/run.json --workspace runs/observability-demo --trace
uv run --no-sync titrate evaluate --reference fixtures/synthetic/reference.json \
  --reference-source fixtures/synthetic/reference-source.json \
  --estimate runs/observability-demo/estimate.json --output runs/observability-demo/benchmark.json \
  --mlflow-dir runs/observability-demo/mlflow
```

`spans.jsonl` はローカルのトレースです。`events.jsonl` には実行 ID と処理段階を記録します。
各コマンドは個別のトレースを開始し、共通の実行 ID で相互に対応付けられます。
確認済みのコミットを記録する場合はサブコマンドの前に `--code-commit FULL_SHA` を指定します。
指定がなくてもローカルの記録にコードのハッシュが残ります。

評価では MLflow の処理前に `benchmark.json` を保存します。報告には入力マニフェストのハッシュと
モデルの実行 ID が含まれます。MLflow は指定したローカル SQLite と成果物ディレクトリを使用し、
使用状況の送信と OTLP への転送を無効にします。合成例では共通ペア 1 件の変化量の偏りは
設定どおり +5 tC です。評価と追跡のインターフェースを確認する例です。

GitHub の `local-observability` ジョブで実際の SDK を確認します。
インストール後にローカルで実行する場合は次のコマンドを使います。

```sh
uv run --no-sync python -m pytest -q tests/test_observability.py tests/test_tracking.py
```

最初の LangGraph 統合と合成データ限定の検証は、[ローカルワークフローの仕様](specs/local-workflow.ja.md)に定めます。
