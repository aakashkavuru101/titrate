# 天竜のサンプル利用条件と監査

[English](tenryu-data-rights.md)

チェックサムを固定した 2024・2025 年の原本を監査します。個々の林分を選択・正規化
する前に、結合の集計結果を記録します。

## 受入条件

- AC1: 2 形式の森林簿、両年度の計画図とコード表を取得し、チェックサムを記録します。
- AC2: CSV と XLSX を逐次読み取り、キーの値を出力せずに重複数と欠測数を集計します。
- AC3: 出典の齢級境界を保ち、地上部に限定した換算例を再現します。
- AC4: 元の識別子を出力せず、単独キーと複合キーの結合件数を集計します。

## テストの根拠

- AC2: `test_register_audit.RegisterAuditTest.test_counts_duplicates_without_exposing_identifiers`
- AC2: `test_register_audit.RegisterAuditTest.test_audits_xlsx_without_conflating_text_and_numeric_keys`
- AC3: `test_factor_candidate.FactorCandidateTest.test_aboveground_conversion_at_age_boundary`
- AC3: `test_factor_candidate.FactorCandidateTest.test_open_ended_age_range_rejects_overlaps`
- AC4: `test_tenryu_audit.TenryuAuditTest.test_audit_groups_composite_keys_and_reports_only_aggregates`

## レビュー時の確認事項

- AC1: 集計監査が利用者の取得した原本を対象とし、公開する派生データの範囲が適切か確認してください。
- AC3: 実証の材積定義と対象範囲への適用について、森林分野の専門家が係数案を確認しましたか。
