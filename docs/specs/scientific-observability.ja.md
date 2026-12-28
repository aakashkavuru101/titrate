# 科学的可観測性フェーズ

[English](scientific-observability.md)

## バッチとタスク

| バッチ | タスク |
| --- | --- |
| 1. 実行の識別 | 1. 作業ディレクトリに依存しない入力マニフェストのハッシュ。2. 実行、入力、実装、モデル、任意のコミットの関連付け。 |
| 2. ローカル OpenTelemetry | 3. 処理、空間処理、計算の計測。4. 明示的に有効化するローカル出力と、機微情報を出さない障害処理。5. 出力の一致とオフライン時の動作をテスト。 |
| 3. 科学的追跡 | 6. 評価の来歴と再現できる合成参照例。7. 集計指標と成果物のローカル MLflow 保存。8. SDK を使った両経路の検証と CI への追加。 |

## 受入条件

- AC1: 実行とトレースを対応付け、推定結果のバイト列を変更しません。
- AC2: 計測または追跡に失敗しても、科学的な処理の結果や元のエラーを確認できます。
- AC3: 評価の集計指標と根拠を作業領域に保存し、外部への成果物転送を拒否します。
- AC4: 実際の SDK で確認し、実行できなかった確認は明示します。

## テストの根拠

- AC1: `test_observability.ObservabilityTest.test_trace_correlates_stages_without_changing_estimate`
- AC1: `test_observability.ObservabilityTest.test_manifest_fingerprint_ignores_manifest_order`
- AC2: `test_observability.ObservabilityTest.test_tracing_failure_preserves_scientific_failure_and_redacts_message`
- AC2: `test_evaluation.EvaluationWorkflowTest.test_evaluate_command_checks_reference_and_support`
- AC3: `test_tracking.TrackingTest.test_sends_only_local_reference_tags_and_aggregate_report`
- AC3: `test_tracking.TrackingTest.test_rejects_existing_remote_artifact_destination`
- AC4: `test_observability.ObservabilityTest.test_cli_exports_local_spans_with_parent_correlation`
- AC4: `test_tracking.TrackingTest.test_mlflow_round_trip_in_sqlite`

## 検証範囲

既定のインストールとオフライン実行はどちらの依存関係も必要としません。専用の CI ジョブで
両 SDK を導入し、パッケージが未導入の場合にスキップする実際のローカル出力を検証します。
合成参照例は計測・追跡の確認用です。天竜の伐採変化量の精度は検証していません。
