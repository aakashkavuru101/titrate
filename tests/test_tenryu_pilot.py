import unittest

from shapely.geometry import box

from forestcarbon.tenryu_pilot import RegisterRecord, build_pilot


def candidate(species):
    return RegisterRecord(species, 30, 1.0, 100.0)


class TenryuPilotTest(unittest.TestCase):
    def test_selects_one_safe_record_per_species(self):
        keys = {
            label: (label, "0", "1")
            for label in (
                "a-sugi",
                "b-overlap",
                "c-hinoki",
                "d-changed",
                "e-duplicate",
                "f-missing",
            )
        }
        a, b, c, d, e, f = keys.values()
        records = {key: [candidate("hinoki")] for key in (a, b, c, d, e, f)}
        records[a] = [candidate("sugi")]
        records[e].append(candidate("hinoki"))
        before = {
            a: [box(0, 0, 10, 10)],
            b: [box(5, 0, 15, 10)],
            c: [box(20, 0, 30, 10)],
            d: [box(40, 0, 50, 10)],
            e: [box(50, 0, 60, 10)],
        }
        after = dict(before)
        after[d] = [box(40, 0, 55, 10)]
        result = build_pilot(records, records, before, after)
        self.assertEqual([row["species"] for row in result["stands"]], ["sugi", "hinoki"])
        self.assertEqual([row["source_key"][0] for row in result["stands"]], ["a-sugi", "c-hinoki"])
        self.assertEqual(result["summary"]["excluded"]["changed_geometry"], 1)
        self.assertEqual(result["summary"]["excluded"]["duplicate_composite"], 1)
        self.assertEqual(result["summary"]["excluded"]["missing_polygon"], 1)
        self.assertEqual(result["summary"]["selected_common_area_m2"], 200)
        self.assertEqual(result["status"], "candidate_only")
        self.assertIsNone(result["volume_basis"])

    def test_abstains_if_only_overlapping_pair_exists(self):
        sugi, hinoki = ("sugi", "0", "1"), ("hinoki", "0", "1")
        records = {sugi: [candidate("sugi")], hinoki: [candidate("hinoki")]}
        maps = {sugi: [box(0, 0, 10, 10)], hinoki: [box(5, 0, 15, 10)]}
        with self.assertRaisesRegex(ValueError, "non-overlapping sugi and hinoki pair"):
            build_pilot(records, records, maps, maps)
