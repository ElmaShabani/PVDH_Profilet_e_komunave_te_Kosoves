"""Reviews IQR outlier flags and removes inaccurate findings.

Each IQR flag goes through two checks:
1. Source check: the feature is recomputed from the validated census cells. A value that
   does not match is a processing error; that municipality is removed from the cleaned set.
2. Robust check: the modified z-score (median and MAD, Iglewicz & Hoaglin) must exceed 3.5.
   The IQR rule flags many values of a small, skewed sample; a flag that this check does
   not confirm is a false positive and is removed from the outlier list.

Confirmed outliers are real census values: they stay in the data and are marked.
"""
import argparse
import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "phase2"))
detection = importlib.import_module("01_outlier_detection")

POPULATION = ROOT / "data/processed/population_validated.csv"
OUTPUT = detection.OUTPUT
REPORT_DIR = ROOT / "results"
IDENTIFIERS = detection.IDENTIFIERS
FEATURES = detection.FEATURES

CHILDREN = ["0-4", "5-9", "10-14"]
OLDER = ["65-69", "70-74", "75-79", "80-84", "85+"]
ROBUST_THRESHOLD = 3.5
SOURCE_TOLERANCE = 1e-6
SMALL_POPULATION = 5000

DATA_ERROR = "data_error"
CONFIRMED = "confirmed"
FALSE_POSITIVE = "false_positive"


def recompute_features(population, year):
    """Recomputes the modeling features for every municipality from the validated cells."""
    cells = population.loc[population.year.eq(year)]
    if cells.empty:
        raise ValueError(f"No validated population cells for {year}.")
    values = cells.population.astype("float64")

    def total(mask):
        return values.where(mask, 0.0).groupby(cells.municipality).sum()

    everyone = total(pd.Series(True, index=cells.index))
    working = ~cells.age_group.isin(CHILDREN + OLDER)
    features = pd.DataFrame({
        "children_share_pct": total(cells.age_group.isin(CHILDREN)) / everyone * 100,
        "older_share_pct": total(cells.age_group.isin(OLDER)) / everyone * 100,
        "working_age_sex_ratio": total(working & cells.sex.eq("male"))
        / total(working & cells.sex.eq("female")) * 100,
        "urban_share_pct": total(cells.settlement_type.eq("urban")) / everyone * 100,
    })
    features["total_population"] = everyone
    return features


def robust_z_scores(selected):
    """Modified z-score 0.6745 * (x - median) / MAD for each feature."""
    values = selected.set_index("municipality")[FEATURES].astype("float64")
    deviation = values - values.median()
    mad = deviation.abs().median()
    scores = 0.6745 * deviation / mad.replace(0.0, np.nan)
    # With MAD = 0, any value different from the median is as extreme as possible.
    zero_mad = mad.eq(0.0)
    scores.loc[:, zero_mad] = np.sign(deviation.loc[:, zero_mad]) * np.inf
    return scores


def review_outliers(flags, selected, population, year):
    missing = set(detection.OUTPUT_COLUMNS) - set(flags.columns)
    if missing:
        raise ValueError(f"Outlier report columns missing: {', '.join(sorted(missing))}.")
    if not flags.year.eq(year).all() or not selected.year.eq(year).all():
        raise ValueError("Outlier flags and features must belong to the requested year.")
    unknown = set(flags.municipality) - set(selected.municipality)
    if unknown:
        raise ValueError(f"Flags for municipalities not in the feature set: {', '.join(sorted(unknown))}.")

    recomputed = recompute_features(population, year)
    scores = robust_z_scores(selected)
    review = flags.copy()
    review["recomputed_value"] = [
        recomputed.at[m, f] if m in recomputed.index else np.nan
        for m, f in zip(review.municipality, review.feature)
    ]
    review["robust_z"] = [scores.at[m, f] for m, f in zip(review.municipality, review.feature)]
    review["total_population"] = review.municipality.map(recomputed.total_population)
    review["small_population"] = review.total_population.lt(SMALL_POPULATION)

    mismatch = ~np.isclose(review.value, review.recomputed_value, rtol=0, atol=SOURCE_TOLERANCE)
    confirmed = review.robust_z.abs().gt(ROBUST_THRESHOLD)
    review["decision"] = np.select([mismatch, confirmed], [DATA_ERROR, CONFIRMED], FALSE_POSITIVE)
    review["reason"] = np.select(
        [mismatch, confirmed],
        [
            "value does not match the validated census cells",
            f"confirmed by modified z-score (|z| > {ROBUST_THRESHOLD}); real census value, kept",
        ],
        f"not confirmed by modified z-score (|z| <= {ROBUST_THRESHOLD}); IQR flag removed",
    )
    return review


def clean_features(selected, review):
    """Drops municipalities with data errors and marks the confirmed outlier features."""
    errors = set(review.loc[review.decision.eq(DATA_ERROR), "municipality"])
    cleaned = selected.loc[~selected.municipality.isin(errors)].reset_index(drop=True)
    marked = (
        review.loc[review.decision.eq(CONFIRMED)]
        .groupby("municipality").feature.agg(lambda names: ";".join(sorted(names)))
    )
    cleaned["confirmed_outlier_features"] = cleaned.municipality.map(marked).fillna("")
    return cleaned, sorted(errors)


def write_report(review, cleaned, removed, selected, year):
    counts = review.decision.value_counts()
    columns = ["municipality", "feature", "value", "robust_z", "small_population", "decision"]
    lines = [
        "ASKdata - Outlier Review and Treatment Report",
        "",
        f"Census year: {year}",
        f"Municipalities checked: {len(selected)}",
        f"IQR flags reviewed: {len(review)}",
        f"Confirmed outliers (kept and marked): {counts.get(CONFIRMED, 0)}",
        f"False positives removed from the outlier list: {counts.get(FALSE_POSITIVE, 0)}",
        f"Data errors (municipality removed from cleaned set): {counts.get(DATA_ERROR, 0)}",
        f"Municipalities in cleaned set: {len(cleaned)}",
        f"Removed municipalities: {', '.join(removed) if removed else 'none'}",
        "",
        "METHOD",
        "1. Source check: every flagged value is recomputed from population_validated.csv;",
        f"   a difference above {SOURCE_TOLERANCE} marks a processing error.",
        "2. Robust check: modified z-score = 0.6745 * (x - median) / MAD;",
        f"   |z| > {ROBUST_THRESHOLD} confirms the outlier, otherwise the IQR flag is a false positive.",
        f"small_population marks municipalities under {SMALL_POPULATION} inhabitants, whose",
        "shares move strongly with few people; it is shown for interpretation only.",
        "",
        "FLAGS",
        review[columns].to_string(index=False, float_format="{:.3f}".format) if len(review) else "none",
    ]
    path = REPORT_DIR / f"outlier_treatment_report_{year}.txt"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="Review IQR outlier flags and remove inaccurate findings.")
    parser.add_argument("--year", type=int, choices=[2011, 2024], default=2024)
    year = parser.parse_args().year

    flags_path = OUTPUT / f"municipality_outliers_{year}.csv"
    features_path = detection.MODELING / f"selected_features_{year}.csv"
    for path, step in [(flags_path, "phase2/01_outlier_detection.py"),
                       (features_path, "phase1/06_feature_scaling.py"),
                       (POPULATION, "phase1 preprocessing")]:
        if not path.is_file():
            raise FileNotFoundError(f"Run {step} --year {year} first: {path}")

    flags = pd.read_csv(flags_path, dtype={"municipality": "string", "year": "int64"})
    selected = pd.read_csv(features_path, dtype={"municipality": "string", "year": "int64"})
    population = pd.read_csv(POPULATION, dtype={"municipality": "string", "year": "int64"})

    review = review_outliers(flags, selected, population, year)
    cleaned, removed = clean_features(selected, review)
    confirmed = review.loc[review.decision.eq(CONFIRMED), detection.OUTPUT_COLUMNS + ["robust_z"]]

    review.to_csv(OUTPUT / f"outlier_review_{year}.csv", index=False, encoding="utf-8")
    confirmed.to_csv(OUTPUT / f"confirmed_outliers_{year}.csv", index=False, encoding="utf-8")
    cleaned.to_csv(OUTPUT / f"cleaned_features_{year}.csv", index=False, encoding="utf-8")
    report = write_report(review, cleaned, removed, selected, year)

    counts = review.decision.value_counts()
    print(f"Year: {year} | Flags reviewed: {len(review)} | Confirmed: {counts.get(CONFIRMED, 0)} | "
          f"False positives: {counts.get(FALSE_POSITIVE, 0)} | Data errors: {counts.get(DATA_ERROR, 0)}")
    print(f"Cleaned features: {len(cleaned)} municipalities")
    print(f"Report saved to {report}")


if __name__ == "__main__":
    main()
