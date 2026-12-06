import importlib
import sys
import unittest
from pathlib import Path

import pandas as pd


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase2"))
detection = importlib.import_module("01_outlier_detection")
treatment = importlib.import_module("01b_outlier_treatment")

AGES = treatment.CHILDREN + [
    "15-19", "20-24", "25-29", "30-34", "35-39", "40-44", "45-49", "50-54", "55-59", "60-64",
] + treatment.OLDER


def population(older_counts):
    """Census cells per municipality: 100 people per cell, older cells set from older_counts."""
    records = []
    for municipality, older in older_counts.items():
        for settlement in ["urban", "rural"]:
            for sex in ["male", "female"]:
                for age in AGES:
                    records.append({
                        "municipality": municipality, "year": 2024, "settlement_type": settlement,
                        "sex": sex, "age_group": age, "population": older if age in treatment.OLDER else 100,
                    })
    return pd.DataFrame(records)


def features_from(cells):
    recomputed = treatment.recompute_features(cells, 2024)[treatment.FEATURES]
    return recomputed.rename_axis("municipality").reset_index().assign(year=2024)


class OutlierTests(unittest.TestCase):
    def setUp(self):
        # Spread of older cells; "Far" is extreme, "Edge" is just past the IQR fence.
        older = {f"M{index:02d}": 100 + index for index in range(12)}
        older |= {"Edge": 122, "Far": 400}
        self.cells = population(older)
        self.selected = features_from(self.cells)
        self.flags = detection.detect_outliers(self.selected, 2024)

    def test_recomputed_features_match_definitions(self):
        row = treatment.recompute_features(population({"A": 100}), 2024).loc["A"]
        self.assertAlmostEqual(row.children_share_pct, 3 / 18 * 100)
        self.assertAlmostEqual(row.older_share_pct, 5 / 18 * 100)
        self.assertAlmostEqual(row.working_age_sex_ratio, 100)
        self.assertAlmostEqual(row.urban_share_pct, 50)

    def test_iqr_flags_both_extreme_and_marginal_values(self):
        flagged = set(self.flags.loc[self.flags.feature.eq("older_share_pct"), "municipality"])
        self.assertEqual(flagged, {"Edge", "Far"})

    def test_review_confirms_extreme_and_rejects_marginal_flag(self):
        review = treatment.review_outliers(self.flags, self.selected, self.cells, 2024)
        decision = review.loc[review.feature.eq("older_share_pct")].set_index("municipality").decision
        self.assertEqual(decision["Far"], treatment.CONFIRMED)
        self.assertEqual(decision["Edge"], treatment.FALSE_POSITIVE)

    def test_value_not_matching_source_is_data_error_and_removed(self):
        flags = self.flags.copy()
        flags.loc[flags.municipality.eq("Far"), "value"] += 5
        review = treatment.review_outliers(flags, self.selected, self.cells, 2024)
        self.assertIn(treatment.DATA_ERROR, set(review.loc[review.municipality.eq("Far"), "decision"]))
        cleaned, removed = treatment.clean_features(self.selected, review)
        self.assertEqual(removed, ["Far"])
        self.assertNotIn("Far", set(cleaned.municipality))

    def test_cleaned_features_keep_and_mark_confirmed_outliers(self):
        review = treatment.review_outliers(self.flags, self.selected, self.cells, 2024)
        cleaned, removed = treatment.clean_features(self.selected, review)
        self.assertEqual(removed, [])
        self.assertEqual(len(cleaned), len(self.selected))
        marks = cleaned.set_index("municipality").confirmed_outlier_features
        self.assertIn("older_share_pct", marks["Far"])
        self.assertEqual(marks["Edge"], "")

    def test_flags_for_unknown_municipality_are_rejected(self):
        flags = self.flags.copy()
        flags.loc[0, "municipality"] = "Unknown"
        with self.assertRaises(ValueError):
            treatment.review_outliers(flags, self.selected, self.cells, 2024)


if __name__ == "__main__":
    unittest.main()
