# 天竜のサンプル利用条件と監査

[English](tenryu-data-rights.md)

2024・2025 年の原本を対象とした初回監査を準備します。公開サイトの資料情報は確認済みで、
原本の取得と監査は未完了です。

## 受入条件

- AC1: 2 形式の森林簿、両年度の計画図とコード表を取得し、チェックサムを記録します。
- AC2: CSV と XLSX を逐次読み取り、キーの値を出力せずに重複数と欠測数を集計します。
- AC3: 出典の齢級境界を保ち、地上部に限定した換算例を再現します。

## テストの根拠

- AC2: `test_register_audit.RegisterAuditTest.test_counts_duplicates_without_exposing_identifiers`
- AC2: `test_register_audit.RegisterAuditTest.test_audits_xlsx_without_conflating_text_and_numeric_keys`
- AC3: `test_factor_candidate.FactorCandidateTest.test_aboveground_conversion_at_age_boundary`
- AC3: `test_factor_candidate.FactorCandidateTest.test_open_ended_age_range_rejects_overlaps`

## レビュー時の確認事項

- AC1: 資料固有の利用上の注記を含め、原本とチェックサムを独立して確認できましたか。
- AC3: 実証の材積定義と対象範囲への適用について、森林分野の専門家が係数案を確認しましたか。
