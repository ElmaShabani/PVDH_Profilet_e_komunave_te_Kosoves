import importlib
import sys
import unittest
from pathlib import Path

import pandas as pd


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase2"))
exploration = importlib.import_module("02_exploration")


def population(counts_2011=None, counts_2024=None, municipality="Example", urban_2011=True):
    """Builds urban/rural, male/female records with 100 people per cell unless overridden."""
    records = []
    for year, overrides in [(2011, counts_2011 or {}), (2024, counts_2024 or {})]:
        for settlement in ["urban", "rural"]:
            for sex in ["male", "female"]:
                for age in exploration.AGE_GROUPS:
                    value = overrides.get((settlement, sex, age), 100)
                    if settlement == "urban" and year == 2011 and not urban_2011:
                        value = 0
                    records.append({
                        "municipality": municipality, "year": year, "settlement_type": settlement,
                        "sex": sex, "age_group": age, "population": value,
                        "coverage_status": exploration.OK,
                    })
    return pd.DataFrame(records).astype({"population": "Int64"})


class CohortTests(unittest.TestCase):
    def test_cohort_weights_follow_thirteen_year_gap(self):
        counts_2024 = {
            (settlement, sex, "10-14"): 50 for settlement in ["urban", "rural"] for sex in ["male", "female"]
        } | {
            (settlement, sex, "15-19"): 200 for settlement in ["urban", "rural"] for sex in ["male", "female"]
        }
        full = exploration.with_totals(population(counts_2024=counts_2024))
        cohorts = exploration.cohort_retention(full).set_index(exploration.GROUP + ["cohort_2011"])
        row = cohorts.loc[("Example", "urban", "male", "0-4")]
        # Ages 13-14 come from 10-14 (2/5) and ages 15-17 from 15-19 (3/5).
        self.assertAlmostEqual(row.population_2024_estimated, 0.4 * 50 + 0.6 * 200)
        self.assertEqual(row.age_2024, "13-17")
        self.assertAlmostEqual(row.retention_pct, 140)
        total = cohorts.loc[("Example", "all", "all", "0-4")]
        self.assertAlmostEqual(total.population_2011, 400)
        self.assertAlmostEqual(total.population_2024_estimated, 4 * 140)

    def test_oldest_cohort_stops_before_open_age_group(self):
        cohorts = exploration.cohort_retention(exploration.with_totals(population()))
        self.assertEqual(cohorts["cohort_2011"].iloc[-1], "65-69")
        self.assertEqual(set(cohorts["age_2024"]) & {"83-87"}, set())

    def test_missing_cell_keeps_cohort_missing(self):
        data = population()
        data.loc[data.index[0], "population"] = pd.NA
        full = exploration.with_totals(data)
        cohorts = exploration.cohort_retention(full).set_index(exploration.GROUP + ["cohort_2011"])
        self.assertTrue(pd.isna(cohorts.loc[("Example", "all", "all", "0-4"), "retention_pct"]))

    def test_reclassified_settlements_are_flagged_and_not_ranked(self):
        data = pd.concat([population(), population(municipality="NewTown", urban_2011=False)])
        reclassified = exploration.reclassified_municipalities(data)
        self.assertEqual(reclassified, ["NewTown"])
        summary = exploration.cohort_summary(
            exploration.cohort_retention(exploration.with_totals(data)), reclassified
        )
        urban = summary.loc[summary["municipality"].eq("NewTown") & summary["settlement_type"].eq("urban")]
        self.assertTrue(urban["settlement_reclassified"].all())
        self.assertTrue(urban["loss_rank"].isna().all())


class SexRatioTests(unittest.TestCase):
    def test_sex_ratio_by_band(self):
        counts = {("rural", "male", age): 120 for age in ["25-29", "30-34", "35-39"]}
        ratios = exploration.sex_ratio_by_band(exploration.with_totals(population(counts_2011=counts)))
        row = ratios.set_index(["year", "settlement_type", "age_band"]).loc[(2011, "rural", "25-39")]
        self.assertAlmostEqual(row.sex_ratio, 120)
        self.assertTrue(row.small_base)
        everywhere = ratios.set_index(["year", "settlement_type", "age_band"]).loc[(2011, "all", "25-39")]
        self.assertAlmostEqual(everywhere.sex_ratio, (360 + 300) / 600 * 100)


class StatisticsTests(unittest.TestCase):
    def test_describe(self):
        frame = pd.DataFrame({"group": ["a"] * 4, "x": [1.0, 2.0, 3.0, 4.0]})
        stats = exploration.describe(frame, ["group"], ["x"]).iloc[0]
        self.assertEqual(stats.n, 4)
        self.assertAlmostEqual(stats["mean"], 2.5)
        self.assertAlmostEqual(stats["median"], 2.5)
        self.assertAlmostEqual(stats.iqr, 1.5)

    def test_cv_requires_positive_values(self):
        frame = pd.DataFrame({"group": ["a"] * 3 + ["b"] * 3, "x": [-10.0, 0.0, 12.0, 10.0, 20.0, 30.0]})
        stats = exploration.describe(frame, ["group"], ["x"]).set_index("group")
        self.assertTrue(pd.isna(stats.loc["a", "cv_pct"]))
        self.assertAlmostEqual(stats.loc["b", "cv_pct"], 50)

    def test_format_statistics_lists_every_indicator(self):
        frame = pd.DataFrame({"year": [2011, 2011, 2024, 2024], "x": [1.0, 3.0, 2.0, 4.0]})
        text = exploration.format_statistics(exploration.describe(frame, ["year"], ["x"]), ["year"])
        self.assertIn("2011", text)
        self.assertIn("2024", text)
        self.assertIn("median", text)

    def test_small_settlement_ratios_are_masked(self):
        indicators = pd.DataFrame({
            "settlement_type": ["rural", "urban", "all"],
            "total_population": [18, 5000, 500],
            **{name: [300.0, 50.0, 40.0] for name in exploration.SUMMARY_INDICATORS
               if name != "total_population"},
        })
        masked = exploration.mask_small_settlements(indicators)
        self.assertTrue(pd.isna(masked.loc[0, "ageing_index"]))
        self.assertEqual(masked.loc[0, "total_population"], 18)
        self.assertEqual(masked.loc[1, "ageing_index"], 50)
        # Municipality totals are never masked.
        self.assertEqual(masked.loc[2, "ageing_index"], 40)

    def test_national_sex_ratio_leaves_out_reclassified_settlements(self):
        stable = population(counts_2011={("urban", "male", "0-4"): 200})
        changed = population(municipality="NewTown", urban_2011=False)
        full = exploration.with_totals(pd.concat([stable, changed]))
        national = exploration.national_sex_ratio_by_age(full, ["NewTown"]).set_index(
            ["year", "settlement_type", "age_group"]
        )
        self.assertAlmostEqual(national.loc[(2011, "urban", "0-4"), "sex_ratio"], 200)
        # Totals keep every municipality: (200 urban + 100 rural) + (0 urban + 100 rural).
        self.assertEqual(national.loc[(2011, "all", "0-4"), "male_population"], 400)

    def test_per_100_leaves_zero_denominator_missing(self):
        result = exploration.per_100(pd.Series([1, 1]), pd.Series([0, 4]))
        self.assertTrue(pd.isna(result.iloc[0]))
        self.assertAlmostEqual(result.iloc[1], 25)


if __name__ == "__main__":
    unittest.main()
