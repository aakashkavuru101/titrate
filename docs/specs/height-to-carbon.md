# M2 P8 · Candidate height-to-carbon method

[日本語](height-to-carbon.ja.md)

Product specification §16 requires a "validated LiDAR-to-AGB method", with equation IDs, coefficient sources and uncertainty, before LiDAR can support a reference pair. This phase selects a published method and pins it before any before-and-after result is seen.

**Result: a Japanese sugi and hinoki equation is pinned as a candidate. Its error is small enough to measure a clear-cut of tall forest and far too large to measure yearly growth.** It is not validated on independent plots, and the older Tenryu height maps cannot use it yet.

| Batch | Tasks |
| --- | --- |
| 1. Method review | 1. Compare published LiDAR equations for sugi and hinoki. 2. Check the chosen slope against other Japanese studies. |
| 2. Pinned conversion | 3. Pin the equation, its input definition and its error. 4. Convert volume with the existing above-ground coefficients. |
| 3. Verification and handoff | 5. Test values, limits and refusals. 6. Record use and gaps in English and Japanese. |

## Acceptance criteria

- AC1: Return above-ground carbon only, with the fit error in the same unit.
- AC2: Report the range given by the other published slopes.
- AC3: Refuse a height statistic, species or height that the equation does not cover.
- AC4: Keep the equation a cited candidate until it is validated.

## Test evidence

- AC1: `test_lidar_stock.LidarStockTest.test_converts_height_to_above_ground_carbon_only`
- AC2: `test_lidar_stock.LidarStockTest.test_reports_the_range_given_by_other_studies`
- AC3: `test_lidar_stock.LidarStockTest.test_rejects_other_height_statistics_species_and_ranges`
- AC4: `test_lidar_stock.LidarStockTest.test_equation_file_stays_a_cited_candidate`

## The method

Kodani and Awaya measured 24 plots in western Shikoku, from unplanted ground to 79-year-old stands, under LiDAR with 2 points per m². [Paper, equation 20, Table 4](https://www.jstage.jst.go.jp/article/jsprs/52/2/52_44/_pdf#page=7)

**Stem volume (m³/ha) = 28.5 × mean canopy height (m)**, with a fit RMSE of 105.7 m³/ha.

The mean uses every first return in the stand, ground hits included. Titrate then applies its [existing coefficients](../../configs/factors/moe-table3-candidate.json) for wood density, above-ground expansion and carbon fraction.

| Study | Forest | Slope | Plots |
| --- | --- | ---: | ---: |
| Kodani and Awaya 2013, pinned | Shikoku, sugi and hinoki | 28.5 | 24 |
| Takejima et al. 2006 | Gifu, hinoki | 27 | 21 |
| Tsuzuki et al. 2008 | Ehime, sugi and hinoki with pine and broadleaf | 31.9 | 219 |
| Imai et al. 2008 | Aomori, Gifu and Tokyo, sugi and hinoki | 36, intercept −18.8 | 19 |

The last three rows come from [Table 6 of the same paper](https://www.jstage.jst.go.jp/article/jsprs/52/2/52_44/_pdf#page=9). Their original papers were not checked.

### Why this equation

- **It needs one height value.** The paper's more precise two-variable equation (RMSE 68.2 m³/ha) needs canopy-density and last-return measures that differ between surveys. The authors recommend first returns for comparisons.
- **It passes through zero,** so cleared ground gives no volume.
- **The paper's own carbon equation includes roots.** Titrate counts above-ground carbon only, so it uses the volume equation instead.

A drone study of 20 sugi and hinoki plots in Kyushu found a similar error for height alone, 131.7 m³/ha with leave-one-out testing. It used photographs, not LiDAR. [Ota et al. 2017](https://doi.org/10.3390/f8090343)

## What it can measure

Worked example for a stand over 20 years old with a mean canopy height of 20 m. This is not a Tenryu result.

| Species | Above-ground carbon | Fit error (RMSE) | Range from the other slopes |
| --- | ---: | ---: | ---: |
| Sugi | 110.8 tC/ha | 20.6 | 105.0 to 136.4 |
| Hinoki | 147.8 tC/ha | 27.4 | 140.0 to 181.8 |

- **Clear-cuts:** removing this stand is a loss of about 5 times the fit error. The loss exceeds twice the error once the mean height is above about 7.4 m.
- **Growth and light thinning:** these changes are smaller than the error. Do not use this method for them.

## Limits

- The error comes from the same plots used to fit the equation. Error on new sites may be larger.
- No plot is in Shizuoka. The authors expect the slope to transfer, and also call for more cases.
- Two of the three other slopes are higher, so tall stands may hold more carbon than the pinned equation gives.
- Low-density LiDAR can miss the ground in dense stands aged about 10 to 30 years and read too low. The point density of the older Tenryu surveys is not recorded.
- The 25 m limit is a proposed threshold. The tallest plot had a mean tree height of 25.3 m.
- The coefficients carry the open bark, moisture and fit questions from the [B0 assumption](b0-source-assumption.md). The errors above exclude coefficient uncertainty.

## Use

```python
from forestcarbon.lidar_stock import HeightEquation, stock

result = stock(20, "first_return_mean_with_ground", "sugi", 50, equation, factors)
```

`equation` is the [pinned file](../../configs/factors/lidar-volume-candidate.json) loaded as `HeightEquation`, and `factors` is the coefficient file. The caller states which height statistic it has. A mismatch is refused. No command or benchmark uses this method yet.

**The older Tenryu height maps do not qualify yet.** Their publisher does not say whether a 5 m cell holds a mean, a maximum or another value.

## Next evidence

1. Ask Shizuoka's forest planning division how the 5 m cell values were derived, or obtain the original survey data.
2. When the G-Spatial Information Center reopens, read the method notes for the FY2021 survey and compute the same first-return mean from its point cloud.
3. Validate the equation on independent plots before any accuracy claim. A pair can enter the benchmark only through [reference qualification](reference-qualification.md).
