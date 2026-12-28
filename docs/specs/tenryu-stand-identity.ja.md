# M1 P3 · 天竜の林分対応と前後参照データ

[English](tenryu-stand-identity.md)

## バッチとタスク

| バッチ | タスク |
| --- | --- |
| 1. 原本の読込 | 1. チェックサム検証とシェープファイル読込を集計監査と共通化。2. 重複、境界変更、重複面積の除外をテスト。 |
| 2. 実装確認用パイロット | 3. 選定処理とローカル成果物を実装。4. 2024・2025 年の原本で実行。5. 集計結果と来歴を記録。 |
| 3. 前後参照データ | 6. 国内の候補を適格条件で確認。7. 判定と検証結果を記録し、フェーズの PR を準備。 |

## 受入条件

- AC1: 対応の曖昧な行、変更された境界、対応外の記録、重複面積のある選定を除外します。
- AC2: スギ・ヒノキ各 1 件のローカルパイロット、集計報告、原本チェックサムを記録します。
- AC3: 適格な参照と調査候補を区別し、伐採損失検証に不足する証拠を記録します。
- AC4: PR の作成前にバッチ数、タスク数、フェーズの要約を示します。

## テストの根拠

- AC1: `test_tenryu_pilot.TenryuPilotTest.test_selects_one_safe_record_per_species`
- AC1: `test_tenryu_pilot.TenryuPilotTest.test_abstains_if_only_overlapping_pair_exists`
- AC1: `test_tenryu_audit.TenryuAuditTest.test_audit_groups_composite_keys_and_reports_only_aggregates`

## フェーズの根拠

実行結果と残る条件は[パイロットと参照データの報告](../tenryu-pilot.ja.md)に記録します。
