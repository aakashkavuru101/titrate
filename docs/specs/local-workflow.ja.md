# M1 P5 · ベースラインのローカルワークフロー

[English](local-workflow.md)

| バッチ | タスク |
| --- | --- |
| 1. 対象範囲 | 1. 合成データ限定と既存コマンドとの結果一致を仕様に定める。2. 作業領域とローカル入力を必須とする CLI コマンドを追加する。 |
| 2. 実行と復旧 | 3. 既存の取得・準備・推定を LangGraph でつなぐ。4. 入力とエンジンを同期 SQLite チェックポイントに紐付け、作業領域を排他制御する。5. 一時的な I/O エラーの再試行を制限し、再開時に推定結果を検証する。 |
| 3. 検証 | 6. 実 SDK を使い、結果一致、中断、再試行、拒否を CI で検証する。7. ローカル運用と検証手順を日英両言語で記載する。 |

## 受け入れ条件

- AC1: 作業領域を作成する前に、合成データ用の設定と既存のローカル入力ディレクトリを要求する。外部トレースを無効にし、個別コマンドの推定結果とバイト単位で一致させる。
- AC2: 中断後は未完了のステージから再開する。完了済みのステージを再実行せず、検証済みの推定結果を返す。実行の識別情報が変わった場合、完了済みの推定結果が欠損・変更された場合、同じ作業領域を別のワークフローが使用している場合は処理を拒否する。
- AC3: 一時的な I/O エラーに対する試行回数は、各起動の各ノードにつき最大 2 回とする。検証エラーは直ちに返す。

## テスト項目

[英語版のテスト一覧](local-workflow.md#test-evidence)を参照してください。

## 実行と再開

```sh
uv sync --extra orchestration
uv run --no-sync titrate workflow fixtures/synthetic/run.json \
  --workspace runs/workflow-synthetic --import-dir fixtures/synthetic
uv run --no-sync python -m pytest -q tests/test_workflow.py
```

中断後は同じコマンドを再実行してください。成果物、チェックポイント DB、入力ディレクトリを元の場所に保持してください。実行設定、固定した入力、コードの来歴、またはエンジンを変更した場合は、新しい作業領域を使ってください。チェックポイントのファイルはローカルに保持します。排他制御は同じ作業領域のワークフロー同士に適用されます。個別コマンドには別の作業領域を使ってください。

ワークフローは、LangGraph と同期 SQLite チェックポイントを使って Python の地理空間エンジンを固定順序で実行します。グラフの状態にはハッシュと最後に完了したステージを保存します。エンジンは各ステージのイベントを `events.jsonl` に記録し、`estimate.json` を返します。チェックポイント確定前に中断されたノードは再実行される場合があります。エンジンは入力のハッシュを確認し、同じ入力から決定論的に得られる成果物を原子的に書き込みます。個別の操作には `fetch --import-dir`、`prepare`、`estimate` を使います。

[LangGraph のチェックポイント](https://reference.langchain.com/python/langgraph/checkpoints) · [再試行と冪等性](https://docs.langchain.com/oss/python/langgraph/fault-tolerance) · [トレースの制御](https://docs.langchain.com/langsmith/conditional-tracing)

このワークフローでは Python 3.12、LangGraph、SQLite、LangSmith のローカルなトレース制御を使います。既存エンジンは GeoPandas、Shapely、pyproj、Pydantic を使い、与えられた面積と係数から決定論的な B0 推定値を計算します。深層学習のフレームワークは、それが必要なモデル仕様を策定した段階で評価します。天竜の実データに関する科学的な審査は [B0 のレビュー手順](../tenryu-b0.ja.md)に従います。
