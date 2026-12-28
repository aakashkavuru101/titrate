# オフライン決定論的ベースライン

メートル単位の検証済み座標参照系で、日付の異なる二つの林分データを評価します。
入力には内容のハッシュ、利用許可、材積の基準、出典を記録します。天竜の実データと
係数の審査が完了するまでは、合成データで処理を検証します。

## 受入条件

- AC1: 材積の総量と面積当たりの値を整合して換算し、樹種・齢級別の係数を適用します。
  変化量の符号を保持し、ゼロと欠測を区別します。
- AC2: 分割・統合された林分を対応付け、両時点の蓄積量を共通有効範囲で算出します。
  重複する林分は拒否し、対応できない構成要素を記録します。
- AC3: 処理前に入力のハッシュを照合し、用途に対する利用許諾が未確認の資料を拒否します。
- AC4: 再現可能な実験用 JSON と、根拠を参照できる GeoPackage を出力します。

## テストの根拠

- AC1: `test_baseline.BaselineTest.test_signed_change_and_units`
- AC1: `test_baseline.BaselineTest.test_zero_and_missing`
- AC1: `test_baseline.BaselineTest.test_species_age_classes`
- AC2: `test_baseline.BaselineTest.test_split_merge_common_support`
- AC2: `test_baseline.BaselineTest.test_overlapping_inputs_are_rejected`
- AC2: `test_baseline.BaselineTest.test_coverage_threshold_abstains`
- AC3: `test_baseline.PipelineTest.test_hash_and_rights_gate`
- AC3: `test_baseline.PipelineTest.test_recovers_corrupt_cache_and_rejects_stale_preparation`
- AC4: `test_baseline.PipelineTest.test_offline_workflow`
