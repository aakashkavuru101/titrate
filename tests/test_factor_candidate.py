import unittest
from pathlib import Path

from pydantic import ValidationError
from shapely.geometry import box
from test_baseline import part, snapshot

from forestcarbon.baseline import calculate
from forestcarbon.contracts import Factors

FACTORS = Path(__file__).resolve().parents[1] / "configs" / "factors" / "moe-table3-candidate.json"


class FactorCandidateTest(unittest.TestCase):
    def test_aboveground_conversion_at_age_boundary(self):
        factors = Factors.model_validate_json(FACTORS.read_bytes())
        area = box(0, 0, 100, 100)
        for species, expected in (("sugi", (24.8217, 19.4463)), ("hinoki", (32.4105, 25.9284))):
            left = part("before", area, 100)
            right = part("after", area, 100)
            left["components"][0].update(species=species, age_years=20)
            right["components"][0].update(species=species, age_years=21)
            result = calculate(
                snapshot("2024-03-31", left),
                snapshot("2025-03-31", right),
                factors,
                "EPSG:6676",
                0,
            )[0]
            self.assertAlmostEqual(result.c0_tc, expected[0])
            self.assertAlmostEqual(result.c1_tc, expected[1])

    def test_open_ended_age_range_rejects_overlaps(self):
        factors = Factors.model_validate_json(FACTORS.read_bytes())
        data = factors.model_dump()
        later = next(row for row in data["factors"] if row["max_age_years"] is None)
        self.assertEqual(later["min_age_years"], 21)
        data["factors"].append({**later, "min_age_years": 100})
        with self.assertRaisesRegex(ValidationError, "overlapping factor age ranges"):
            Factors.model_validate(data)
