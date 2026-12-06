import os
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent
YEARS = (2011, 2024)


def main():
    results = ROOT / "results"
    results.mkdir(parents=True, exist_ok=True)
    summary_path = results / "phase2_summary.txt"
    summary_path.write_text("INCOMPLETE: phase 2 is running.\n", encoding="utf-8")

    # Phase 1 writes modeling features for one year per run; outlier detection needs both.
    modeling = ROOT / "data/processed/modeling"
    missing = [year for year in YEARS if not (modeling / f"selected_features_{year}.csv").is_file()]
    if missing or not (ROOT / "data/processed/population_validated.csv").is_file():
        years = missing or list(YEARS)
        commands = "; ".join(f"run_phase1.py --year {year}" for year in years)
        summary_path.write_text(f"FAILED: phase 1 outputs missing. Run {commands}.\n", encoding="utf-8")
        raise SystemExit(f"Phase 1 outputs are missing. Run first: {commands}")

    steps = [
        *[(f"Outlier detection {year}", ["phase2/01_outlier_detection.py", "--year", str(year)])
          for year in YEARS],
        *[(f"Outlier treatment {year}", ["phase2/01b_outlier_treatment.py", "--year", str(year)])
          for year in YEARS],
        ("Exploratory statistics", ["phase2/02_exploration.py"]),
        ("Charts", ["phase2/03_visualization.py"]),
        ("Automated tests", ["-m", "unittest", "discover", "-s", "tests", "-v"]),
    ]
    log_path = results / "phase2_run.txt"
    tests_run = 0
    with log_path.open("w", encoding="utf-8") as log:
        for label, arguments in steps:
            completed = subprocess.run(
                [sys.executable, *arguments], cwd=ROOT, capture_output=True, text=True,
                encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            output = completed.stdout + completed.stderr
            log.write(f"=== {label} ===\n{output}\n")
            log.flush()
            if label == "Automated tests":
                match = re.search(r"Ran (\d+) tests?", output)
                tests_run = int(match.group(1)) if match else 0
            if completed.returncode != 0 or (label == "Automated tests" and tests_run == 0):
                summary_path.write_text(f"FAILED: {label}. See {log_path.name}.\n", encoding="utf-8")
                print(output, file=sys.stderr)
                raise SystemExit(f"FAILED: {label}. Full log: {log_path}")
            print(f"PASS: {label}", flush=True)

    outliers = {
        year: pd.read_csv(ROOT / f"data/processed/outliers/municipality_outliers_{year}.csv") for year in YEARS
    }
    reviews = {
        year: pd.read_csv(ROOT / f"data/processed/outliers/outlier_review_{year}.csv") for year in YEARS
    }
    exploration = ROOT / "data/processed/exploration"
    pairs = pd.read_csv(exploration / "correlation_pairs.csv")
    figures = sorted((results / "figures").glob("*.png"))
    summary = (
        "ASKdata - Phase 2 Verification\n\n"
        "Status: PASS\n"
        f"Workflow stages completed: {len(steps)}\n"
        f"Automated tests passed: {tests_run}\n"
        + "".join(
            f"Outlier values flagged {year}: {len(table)} "
            f"({table.municipality.nunique()} municipalities)\n" for year, table in outliers.items()
        )
        + "".join(
            f"Outlier review {year}: {(review.decision == 'confirmed').sum()} confirmed, "
            f"{(review.decision == 'false_positive').sum()} false positives removed, "
            f"{(review.decision == 'data_error').sum()} data errors\n" for year, review in reviews.items()
        )
        + f"Exploration tables: {len(list(exploration.glob('*.csv')))}\n"
        f"Strong correlation pairs: {int(pairs.strong.sum())}\n"
        f"Charts: {len(figures)}\n\n"
        "OUTPUTS\n"
        "Outliers: data/processed/outliers/\n"
        "Outlier treatment reports: results/outlier_treatment_report_<year>.txt\n"
        "Exploration tables: data/processed/exploration/\n"
        "Exploration report: results/exploration_report.txt\n"
        "Charts: results/figures/\n"
    )
    summary_path.write_text(summary, encoding="utf-8")
    print(f"\nPHASE 2 PASSED: {tests_run} tests; {len(figures)} charts.")
    print(f"Final summary: {summary_path}")
    print(f"Full execution log: {log_path}")


if __name__ == "__main__":
    main()
