# M1 P4 · 天竜の決定論的ベースライン

[English](tenryu-deterministic-baseline.md)

## バッチとタスク

| バッチ | タスク |
| --- | --- |
| 1. 出典の根拠 | 1. 県資料で材積の根拠を確認。2. 係数を照合し、残る確認事項を記録。 |
| 2. 審査と入力作成 | 3. 候補と係数ファイルのハッシュに審査を結び付ける。4. 計画資料の時点と共通面積を維持。5. 合成例で正規化、推定、GeoPackage を検証。 |
| 3. 実データ | 6. 保留の審査記録が審査済み経路を停止することを確認。7. 材積基準を明示した暫定 CLI を実データで再実行し、GeoPackage を検証。 |

## 受入条件

- AC1: 対象ファイルの材積基準、係数の適用、利用条件を明示的に審査します。
- AC2: 審査済み入力から、符号付き地上部変化量と計画資料の日付区分を出力します。
- AC3: 暫定経路で仮定と審査状態を記録し、実データの JSON と GeoPackage を再現します。審査済み入力の作成には完了した審査を求めます。

## テストの根拠

- AC1: `test_tenryu_baseline.TenryuBaselineTest.test_pending_review_blocks_handoff_without_creating_outputs`
- AC1: `test_tenryu_baseline.TenryuBaselineTest.test_review_cannot_authorize_changed_candidate`
- AC2: `test_tenryu_baseline.TenryuBaselineTest.test_reviewed_handoff_runs_with_planning_snapshot_dates`
- AC2: `test_baseline.BaselineTest.test_mixed_date_basis_is_rejected`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_pending_review_blocks_handoff_without_creating_outputs`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_scenario_is_reproducible_and_keeps_a_pending_review`
- AC3: `test_tenryu_baseline.TenryuBaselineTest.test_scenario_rejects_changed_inputs_before_writing`

## 検証上の境界

実データの暫定実行を先行します。審査済み結果を作成する前に、材積基準と係数の適合性、利用条件を確認します。

## フェーズの根拠

[B0 の審査と実行](../tenryu-b0.ja.md)を参照してください。暫定 CLI の再現と GIS での読み戻しを確認済みです。審査記録は保留です。
