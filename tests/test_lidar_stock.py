import json
import unittest
from pathlib import Path

from pydantic import ValidationError

from forestcarbon.contracts import Factors
from forestcarbon.lidar_stock import HeightEquation, stock

FACTORS = Path(__file__).resolve().parents[1] / "configs/factors"
EQUATION = HeightEquation.model_validate_json(
    (FACTORS / "lidar-volume-candidate.json").read_bytes()
)
MOE = Factors.model_validate_json((FACTORS / "moe-table3-candidate.json").read_bytes())
MEAN = "first_return_mean_with_ground"


class LidarStockTest(unittest.TestCase):
    def test_converts_height_to_above_ground_carbon_only(self):
        # 28.5 m3/ha per m x 20 m = 570 m3/ha. The factors contain no root ratio.
        for species, carbon, error in (
            ("sugi", 110.84391, 20.55474),
            ("hinoki", 147.79188, 27.40632),
        ):
            result = stock(20, MEAN, species, 50, EQUATION, MOE)
            self.assertAlmostEqual(result.volume_m3_ha, 570)
            self.assertAlmostEqual(result.carbon_tc_ha, carbon, places=4)
            self.assertAlmostEqual(result.fit_rmse_tc_ha, error, places=4)
        self.assertEqual(stock(0, MEAN, "sugi", 1, EQUATION, MOE).carbon_tc_ha, 0)

    def test_reports_the_range_given_by_other_studies(self):
        low, high = stock(20, MEAN, "sugi", 50, EQUATION, MOE).other_studies_tc_ha
        self.assertAlmostEqual(low, 540 * 0.194463, places=3)
        self.assertAlmostEqual(high, 701.2 * 0.194463, places=3)

    def test_rejects_other_height_statistics_species_and_ranges(self):
        for message, args in (
            ("needs first_return_mean", (20, "unspecified_5m_cell", "sugi", 50)),
            ("does not cover", (20, MEAN, "larch", 50)),
            ("outside the range", (26, MEAN, "sugi", 50)),
            ("outside the range", (float("nan"), MEAN, "sugi", 50)),
            ("missing_age", (20, MEAN, "sugi", None)),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                stock(*args, EQUATION, MOE)

    def test_equation_file_stays_a_cited_candidate(self):
        data = json.loads((FACTORS / "lidar-volume-candidate.json").read_text())
        for change in ({"status": "approved"}, {"citation": ""}, {"slope_checks": []}):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                HeightEquation.model_validate(data | change)


if __name__ == "__main__":
    unittest.main()
