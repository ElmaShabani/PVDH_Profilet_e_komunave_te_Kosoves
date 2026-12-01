import argparse
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
MODELING = ROOT / "data/processed/modeling"
OUTPUT = ROOT / "data/processed/outliers"
IDENTIFIERS = ["municipality", "year"]
FEATURES = [
    "children_share_pct",
    "older_share_pct",
    "working_age_sex_ratio",
    "urban_share_pct",
]
OUTPUT_COLUMNS = IDENTIFIERS + [
    "feature", "value", "q1", "q3", "iqr", "lower_bound", "upper_bound", "direction",
]


def detect_outliers(selected, year):
    missing_columns = set(IDENTIFIERS + FEATURES) - set(selected.columns)
    if missing_columns:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing_columns))}.")
    if len(selected) < 4:
        raise ValueError("At least four municipalities are required to calculate IQR fences.")
    if selected[IDENTIFIERS].isna().any().any() or selected.duplicated(IDENTIFIERS).any():
        raise ValueError("Municipality/year identifiers must be complete and unique.")
    if not selected["year"].eq(year).all():
        raise ValueError("All records must belong to the requested census year.")

    values = selected[FEATURES].apply(pd.to_numeric, errors="raise")
    if not np.isfinite(values.to_numpy(dtype="float64", na_value=np.nan)).all():
        raise ValueError("Outlier detection requires finite, nonmissing feature values.")

    quartiles = values.quantile([0.25, 0.75])
    flagged_features = []
    for feature in FEATURES:
        q1, q3 = quartiles[feature]
        iqr = q3 - q1
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr

        below = values[feature].lt(lower_bound)
        above = values[feature].gt(upper_bound)
        flagged = below | above
        findings = selected.loc[flagged, IDENTIFIERS].copy()
        findings["feature"] = feature
        findings["value"] = values.loc[flagged, feature]
        findings["q1"] = q1
        findings["q3"] = q3
        findings["iqr"] = iqr
        findings["lower_bound"] = lower_bound
        findings["upper_bound"] = upper_bound
        findings["direction"] = np.where(below.loc[flagged], "below", "above")
        flagged_features.append(findings)

    return (
        pd.concat(flagged_features, ignore_index=True)[OUTPUT_COLUMNS]
        .sort_values(["feature", "municipality"], ignore_index=True)
    )


def main():
    parser = argparse.ArgumentParser(description="Flag municipal demographic outliers using IQR.")
    parser.add_argument("--year", type=int, choices=[2011, 2024], default=2024)
    year = parser.parse_args().year

    source = MODELING / f"selected_features_{year}.csv"
    if not source.is_file():
        raise FileNotFoundError(f"Run phase1/06_feature_scaling.py --year {year} first: {source}")

    selected = pd.read_csv(source, dtype={"municipality": "string", "year": "int64"})
    findings = detect_outliers(selected, year)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT / f"municipality_outliers_{year}.csv"
    findings.to_csv(output_path, index=False, encoding="utf-8")

    print(f"Year: {year} | Municipalities checked: {len(selected)} | Features: {len(FEATURES)}")
    print(f"Flagged values: {len(findings)} | Flagged municipalities: {findings.municipality.nunique()}")
    if not findings.empty:
        print(findings.to_string(index=False, float_format="{:.3f}".format))
    print(f"Outlier report saved to {output_path}")


if __name__ == "__main__":
    main()
