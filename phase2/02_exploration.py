"""Exploratory analysis: summary and multivariate statistics aligned with the project goals.

Goal 1 - cohorts: 2011 five-year cohorts are followed 13 years forward into 2024.
Goal 2 - sex ratios by age band and settlement type.
Goal 3 - ageing index and dependency ratio for urban and rural parts of each municipality.
Goal 4 - a municipal profile matrix with correlations, prepared for later clustering.
"""
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
POPULATION = ROOT / "data/processed/population_validated.csv"
INDICATORS = ROOT / "data/processed/analysis/demographic_indicators.csv"
OUTPUT = ROOT / "data/processed/exploration"
REPORT = ROOT / "results/exploration_report.txt"

YEARS = (2011, 2024)
CENSUS_GAP = YEARS[1] - YEARS[0]
OK = "no_specific_coverage_warning"
KEY = ["municipality", "year", "settlement_type", "sex", "age_group"]
GROUP = ["municipality", "settlement_type", "sex"]
AGE_GROUPS = [f"{age}-{age + 4}" for age in range(0, 85, 5)] + ["85+"]
# A 13-year gap moves a 5-year cohort across two 2024 groups; the oldest cohorts would
# reach the open 85+ group, so cohorts stop at 2011 ages 65-69.
COHORT_STARTS = range(0, 70, 5)
COHORT_GROUPS = {
    "children_2011_0_14": (0, 5, 10),
    "young_adults_2011_15_29": (15, 20, 25),
    "adults_2011_30_49": (30, 35, 40, 45),
}
SEX_RATIO_BANDS = {
    "15-24": AGE_GROUPS[3:5],
    "25-39": AGE_GROUPS[5:8],
    "40-64": AGE_GROUPS[8:13],
    "15-64": AGE_GROUPS[3:13],
    "65+": AGE_GROUPS[13:],
}
SMALL_BASE = 1000
STRONG_CORRELATION = 0.7
SUMMARY_INDICATORS = [
    "total_population", "children_share_pct", "working_age_share_pct", "older_share_pct",
    "ageing_index", "dependency_ratio", "sex_ratio", "working_age_sex_ratio",
]
PROFILE_FEATURES = [
    "population_change_pct", "children_retention_pct", "young_adults_retention_pct",
    "children_share_pct_2024", "older_share_pct_2024", "dependency_ratio_2024",
    "ageing_index_urban_2024", "ageing_index_rural_2024", "rural_ageing_change",
    "working_age_sex_ratio_2024", "urban_share_pct_2024",
]


def label(start):
    return f"{start}-{start + 4}"


def per_100(numerator, denominator):
    numerator = pd.to_numeric(numerator).astype("float64")
    denominator = pd.to_numeric(denominator).astype("float64")
    return numerator / denominator.where(denominator > 0) * 100


def load_inputs():
    for path in (POPULATION, INDICATORS):
        if not path.is_file():
            raise FileNotFoundError(f"Run run_phase1.py first: {path}")
    population = pd.read_csv(
        POPULATION,
        dtype={column: "string" for column in KEY} | {
            "year": "int64", "population": "Int64", "coverage_status": "string"
        },
    )
    indicators = pd.read_csv(INDICATORS, dtype={"municipality": "string", "settlement_type": "string"})
    return population, indicators


def validate_population(population):
    missing = set(KEY + ["population", "coverage_status"]) - set(population.columns)
    if missing:
        raise ValueError(f"Missing columns: {', '.join(sorted(missing))}.")
    if set(population["year"]) != set(YEARS):
        raise ValueError(f"Expected census years {YEARS}.")
    if set(population["settlement_type"]) != {"urban", "rural"}:
        raise ValueError("Expected only urban and rural source records.")
    if set(population["sex"]) != {"male", "female"}:
        raise ValueError("Expected only male and female source records.")
    if set(population["age_group"]) != set(AGE_GROUPS):
        raise ValueError("Unexpected age groups.")
    if population.duplicated(KEY).any():
        raise ValueError("Duplicate population records found.")
    if not population.groupby(["municipality", "year", "settlement_type", "sex"]).size().eq(18).all():
        raise ValueError("Each municipality/year/settlement/sex group needs all 18 age groups.")


def comparable_municipalities(population):
    """Municipalities with no coverage warning and complete cells in both census years."""
    by_year = population.groupby(["municipality", "year"]).agg(
        coverage_ok=("coverage_status", lambda values: values.eq(OK).all()),
        complete=("population", lambda values: values.notna().all()),
    )
    usable = (by_year["coverage_ok"] & by_year["complete"]).unstack("year")
    usable = usable.reindex(columns=list(YEARS), fill_value=False).fillna(False).astype(bool)
    return sorted(usable.index[usable.all(axis=1)])


def reclassified_municipalities(population):
    """Municipalities whose urban population is zero in one census and positive in the other."""
    urban = population.loc[population["settlement_type"].eq("urban")]
    totals = urban.groupby(["municipality", "year"])["population"].sum(min_count=1).unstack("year")
    has_urban = totals.gt(0)
    return sorted(has_urban.index[has_urban.nunique(axis=1).gt(1)])


def with_totals(population):
    """Adds settlement_type='all' and sex='all' rows; a total needs every component."""
    base = population[KEY + ["population"]]
    settlements = base.groupby(
        ["municipality", "year", "sex", "age_group"], observed=True
    )["population"].sum(min_count=2).reset_index().assign(settlement_type="all")
    combined = pd.concat([base, settlements[KEY + ["population"]]], ignore_index=True)
    sexes = combined.groupby(
        ["municipality", "year", "settlement_type", "age_group"], observed=True
    )["population"].sum(min_count=2).reset_index().assign(sex="all")
    return pd.concat([combined, sexes[KEY + ["population"]]], ignore_index=True)


def age_wide(full):
    wide = full.set_index(KEY)["population"].unstack("age_group")
    return wide[AGE_GROUPS].astype("float64")


def cohort_retention(full):
    """Follows each 2011 five-year cohort into the 2024 ages it has reached.

    Ages inside a 2024 five-year group are assumed to be evenly distributed, so the
    2024 cohort size is a weighted sum of the two groups it overlaps.
    """
    wide = age_wide(full)
    before = wide.xs(YEARS[0], level="year")
    after = wide.xs(YEARS[1], level="year")
    before, after = before.align(after, join="inner", axis=0)
    offset, remainder = divmod(CENSUS_GAP, 5)
    offset *= 5
    lower_weight, upper_weight = (5 - remainder) / 5, remainder / 5
    frames = []
    for start in COHORT_STARTS:
        lower, upper = label(start + offset), label(start + offset + 5)
        estimate = lower_weight * after[lower] + upper_weight * after[upper]
        frames.append(pd.DataFrame({
            "cohort_2011": label(start),
            "age_2024": label(start + CENSUS_GAP),
            "cohort_start": start,
            "population_2011": before[label(start)],
            "population_2024_estimated": estimate,
        }, index=before.index))
    cohorts = pd.concat(frames).reset_index()
    cohorts["retention_pct"] = per_100(cohorts["population_2024_estimated"], cohorts["population_2011"])
    cohorts["change_pct"] = cohorts["retention_pct"] - 100
    return cohorts.sort_values(GROUP + ["cohort_start"], ignore_index=True)


def cohort_summary(cohorts, reclassified):
    starts = {start: group for group, values in COHORT_GROUPS.items() for start in values}
    selected = cohorts.loc[cohorts["cohort_start"].isin(starts)].assign(
        cohort_group=lambda frame: frame["cohort_start"].map(starts)
    )
    # A group total needs every one of its cohorts; partial totals stay missing.
    summary = selected.groupby(GROUP + ["cohort_group"]).agg(
        cohorts=("cohort_start", "size"),
        population_2011=("population_2011", lambda values: values.sum(min_count=len(values))),
        population_2024_estimated=(
            "population_2024_estimated", lambda values: values.sum(min_count=len(values))
        ),
    ).reset_index()
    if not summary["cohorts"].eq(summary["cohort_group"].map(lambda group: len(COHORT_GROUPS[group]))).all():
        raise ValueError("Incomplete cohort groups.")
    summary = summary.drop(columns="cohorts")
    summary["retention_pct"] = per_100(summary["population_2024_estimated"], summary["population_2011"])
    summary["change_pct"] = summary["retention_pct"] - 100
    summary["settlement_reclassified"] = (
        summary["municipality"].isin(reclassified) & summary["settlement_type"].ne("all")
    )
    summary["small_base"] = summary["population_2011"].lt(SMALL_BASE)
    rankable = ~summary["settlement_reclassified"] & ~summary["small_base"]
    # Rank 1 is the largest relative loss within each settlement/sex/cohort comparison.
    summary["loss_rank"] = summary["retention_pct"].where(rankable).groupby(
        [summary["settlement_type"], summary["sex"], summary["cohort_group"]]
    ).rank(method="min").astype("Int64")
    return summary.sort_values(["cohort_group", "settlement_type", "sex", "retention_pct"], ignore_index=True)


def sex_ratio_by_band(full):
    frames = []
    for band, groups in SEX_RATIO_BANDS.items():
        part = full.loc[full["age_group"].isin(groups) & full["sex"].isin(["male", "female"])]
        counts = part.groupby(["municipality", "year", "settlement_type", "sex"])["population"].sum(
            min_count=len(groups)
        ).unstack("sex").reset_index()
        counts.columns.name = None
        frames.append(counts.assign(age_band=band))
    ratios = pd.concat(frames, ignore_index=True).rename(
        columns={"male": "male_population", "female": "female_population"}
    )
    ratios["sex_ratio"] = per_100(ratios["male_population"], ratios["female_population"])
    ratios["small_base"] = ratios[["male_population", "female_population"]].min(axis=1).lt(SMALL_BASE)
    columns = ["municipality", "year", "settlement_type", "age_band",
               "male_population", "female_population", "sex_ratio", "small_base"]
    return ratios[columns].sort_values(["municipality", "year", "settlement_type", "age_band"], ignore_index=True)


def national_sex_ratio_by_age(full, reclassified):
    """Kosovo-level ratios; urban/rural rows use only municipalities with a stable classification."""
    stable = ~(full["municipality"].isin(reclassified) & full["settlement_type"].ne("all"))
    part = full.loc[full["sex"].isin(["male", "female"]) & stable]
    counts = part.groupby(["year", "settlement_type", "age_group", "sex"])["population"].sum(
        min_count=1
    ).unstack("sex").reset_index()
    counts.columns.name = None
    counts["sex_ratio"] = per_100(counts["male"], counts["female"])
    counts["age_group"] = pd.Categorical(counts["age_group"], AGE_GROUPS, ordered=True)
    counts = counts.rename(columns={"male": "male_population", "female": "female_population"})
    return counts.sort_values(["year", "settlement_type", "age_group"], ignore_index=True)


def ageing_profile(indicators, reclassified):
    values = ["total_population", "ageing_index", "dependency_ratio", "older_share_pct",
              "children_share_pct", "working_age_sex_ratio"]
    wide = indicators.pivot(index="municipality", columns=["settlement_type", "year"], values=values)
    wide.columns = [f"{value}_{settlement}_{year}" for value, settlement, year in wide.columns]
    profile = pd.DataFrame(index=wide.index)
    small = pd.Series("", index=wide.index, dtype="string")
    for year in YEARS:
        for value in ["ageing_index", "dependency_ratio"]:
            for settlement in ["all", "urban", "rural"]:
                column = wide[f"{value}_{settlement}_{year}"]
                if settlement != "all":
                    # Ratios for a settlement part of fewer than SMALL_BASE people are too unstable
                    # to compare (e.g. 18 rural residents); they are left missing.
                    column = column.where(wide[f"total_population_{settlement}_{year}"].ge(SMALL_BASE))
                profile[f"{value}_{settlement}_{year}"] = column
        for settlement in ["urban", "rural"]:
            size = wide[f"total_population_{settlement}_{year}"]
            tiny = size.gt(0) & size.lt(SMALL_BASE)
            small = small.mask(tiny, small + f"{settlement}_{year};")
        profile[f"rural_minus_urban_ageing_{year}"] = (
            profile[f"ageing_index_rural_{year}"] - profile[f"ageing_index_urban_{year}"]
        )
        profile[f"urban_share_pct_{year}"] = per_100(
            wide[f"total_population_urban_{year}"], wide[f"total_population_all_{year}"]
        )
    profile["small_base_settlements"] = small.str.rstrip(";").replace("", pd.NA)
    for settlement in ["all", "urban", "rural"]:
        profile[f"{settlement}_ageing_change"] = (
            profile[f"ageing_index_{settlement}_{YEARS[1]}"] - profile[f"ageing_index_{settlement}_{YEARS[0]}"]
        )
    profile["settlement_reclassified"] = profile.index.isin(reclassified)
    young_total = profile[f"ageing_index_all_{YEARS[1]}"].lt(profile[f"ageing_index_all_{YEARS[1]}"].median())
    fast_rural = profile["rural_ageing_change"].ge(profile["rural_ageing_change"].median())
    rural_faster = profile["rural_ageing_change"].gt(profile["urban_ageing_change"])
    # Exploratory flag: a municipality that looks young overall while its rural part ages
    # faster than the median municipality and faster than its own urban part.
    profile["hidden_rural_ageing"] = young_total & fast_rural & (
        rural_faster | profile["settlement_reclassified"]
    )
    extra = wide[[f"children_share_pct_all_{YEARS[1]}", f"older_share_pct_all_{YEARS[1]}",
                  f"working_age_sex_ratio_all_{YEARS[1]}"]]
    extra.columns = ["children_share_pct_2024", "older_share_pct_2024", "working_age_sex_ratio_2024"]
    profile["population_change_pct"] = (
        per_100(wide[f"total_population_all_{YEARS[1]}"], wide[f"total_population_all_{YEARS[0]}"]) - 100
    )
    return profile.join(extra).reset_index()


def municipal_profile(ageing, summary):
    totals = summary.loc[summary["settlement_type"].eq("all") & summary["sex"].eq("all")]
    retention = totals.pivot(index="municipality", columns="cohort_group", values="retention_pct")
    retention.columns = [f"{column.split('_2011')[0]}_retention_pct" for column in retention.columns]
    profile = ageing.set_index("municipality").rename(columns={
        f"dependency_ratio_all_{YEARS[1]}": "dependency_ratio_2024",
        f"ageing_index_urban_{YEARS[1]}": "ageing_index_urban_2024",
        f"ageing_index_rural_{YEARS[1]}": "ageing_index_rural_2024",
        f"urban_share_pct_{YEARS[1]}": "urban_share_pct_2024",
    }).join(retention)
    return profile[PROFILE_FEATURES].reset_index()


def describe(frame, groups, columns):
    long = frame.melt(id_vars=groups, value_vars=columns, var_name="indicator", value_name="value")
    long["value"] = pd.to_numeric(long["value"]).astype("float64")
    long = long.dropna(subset=["value"])
    stats = long.groupby(groups + ["indicator"])["value"].agg(
        n="count", mean="mean", std="std", min="min",
        q1=lambda values: values.quantile(0.25), median="median",
        q3=lambda values: values.quantile(0.75), max="max", skewness="skew",
    ).reset_index()
    stats["iqr"] = stats["q3"] - stats["q1"]
    # The coefficient of variation is meaningful only on a positive ratio scale.
    stats["cv_pct"] = (stats["std"] / stats["mean"] * 100).where(stats["min"].gt(0))
    return stats


def correlations(profile):
    values = profile.set_index("municipality")[PROFILE_FEATURES].astype("float64")
    pearson = values.corr(method="pearson", min_periods=10)
    spearman = values.corr(method="spearman", min_periods=10)
    pairs = []
    for i, left in enumerate(PROFILE_FEATURES):
        for right in PROFILE_FEATURES[i + 1:]:
            n = int(values[[left, right]].dropna().shape[0])
            pairs.append({
                "feature_a": left, "feature_b": right, "n": n,
                "pearson_r": pearson.loc[left, right], "spearman_rho": spearman.loc[left, right],
            })
    pairs = pd.DataFrame(pairs)
    pairs["strong"] = pairs[["pearson_r", "spearman_rho"]].abs().max(axis=1).ge(STRONG_CORRELATION)
    pairs = pairs.reindex(pairs["spearman_rho"].abs().sort_values(ascending=False).index)
    return pearson, spearman, pairs.reset_index(drop=True)


def retention_by_urbanisation(profile):
    frame = profile.dropna(subset=["children_retention_pct", "urban_share_pct_2024"])
    retention = pd.qcut(frame["children_retention_pct"], 4,
                        labels=["Q1 lowest retention", "Q2", "Q3", "Q4 highest retention"])
    urbanisation = pd.qcut(frame["urban_share_pct_2024"], 3,
                           labels=["mostly rural", "mixed", "mostly urban"])
    return pd.crosstab(retention, urbanisation, margins=True, margins_name="total")


def mask_small_settlements(indicators):
    """Leaves ratios missing for urban or rural parts with fewer than SMALL_BASE people."""
    masked = indicators.copy()
    small = masked["settlement_type"].ne("all") & masked["total_population"].lt(SMALL_BASE)
    ratios = [column for column in SUMMARY_INDICATORS if column != "total_population"]
    masked.loc[small, ratios] = np.nan
    return masked


def national_cohort_summary(population, reclassified):
    """Kosovo-level cohort retention.

    Municipality totals use every comparable municipality. Urban/rural rows leave out
    municipalities whose classification changed, otherwise towns created after 2011
    would appear as rural losses and urban gains.
    """
    def summarise(part, scope):
        national = part.assign(municipality=scope).groupby(KEY, observed=True)["population"].sum(
            min_count=1
        ).reset_index()
        return cohort_summary(cohort_retention(with_totals(national)), [])

    totals = summarise(population, "Kosovo")
    stable = population.loc[~population["municipality"].isin(reclassified)]
    split = summarise(stable, "Kosovo (stable urban/rural classification)")
    national = pd.concat([
        totals.loc[totals["settlement_type"].eq("all")],
        split.loc[split["settlement_type"].ne("all")],
    ], ignore_index=True)
    return national.drop(columns=["loss_rank", "settlement_reclassified"])


def build_exploration(population, indicators):
    validate_population(population)
    municipalities = comparable_municipalities(population)
    if len(municipalities) < 10:
        raise ValueError("Too few comparable municipalities for exploratory statistics.")
    population = population.loc[population["municipality"].isin(municipalities)]
    indicators = indicators.loc[
        indicators["municipality"].isin(municipalities) & indicators["year"].isin(YEARS)
    ]
    reclassified = reclassified_municipalities(population)
    full = with_totals(population)
    cohorts = cohort_retention(full)
    summary = cohort_summary(cohorts, reclassified)
    ageing = ageing_profile(indicators, reclassified)
    profile = municipal_profile(ageing, summary)
    pearson, spearman, pairs = correlations(profile)
    national_cohorts = national_cohort_summary(population, reclassified)
    return {
        "municipalities": municipalities,
        "reclassified": reclassified,
        "summary_statistics": describe(
            mask_small_settlements(indicators), ["year", "settlement_type"], SUMMARY_INDICATORS
        ),
        "cohort_retention": cohorts,
        "cohort_summary": summary,
        "national_cohort_summary": national_cohorts,
        "sex_ratio_by_age_band": sex_ratio_by_band(full),
        "national_sex_ratio_by_age": national_sex_ratio_by_age(full, reclassified),
        "ageing_urban_rural": ageing,
        "municipal_profile": profile,
        "profile_statistics": describe(profile.assign(scope="municipality"), ["scope"], PROFILE_FEATURES),
        "correlation_pearson": pearson,
        "correlation_spearman": spearman,
        "correlation_pairs": pairs,
        "retention_by_urbanisation": retention_by_urbanisation(profile),
    }


def format_statistics(stats, groups):
    """Renders summary statistics as a fixed-width table, one row per indicator and group."""
    columns = ["n", "mean", "std", "min", "q1", "median", "q3", "max", "cv_pct", "skewness"]
    table = stats.set_index(["indicator"] + groups)[columns].sort_index()
    table["n"] = table["n"].astype(int)
    return table.to_string(float_format=lambda value: f"{value:,.1f}")


def write_report(results):
    summary = results["cohort_summary"]
    national = results["national_cohort_summary"].set_index(["settlement_type", "sex", "cohort_group"])
    ratios = results["sex_ratio_by_age_band"]
    ageing = results["ageing_urban_rural"]
    pairs = results["correlation_pairs"]
    lines = [
        "ASKdata - Exploratory Analysis Report", "",
        f"Comparable municipalities (no coverage warning, complete cells in {YEARS[0]} and {YEARS[1]}): "
        f"{len(results['municipalities'])}",
        "Municipalities with changed urban/rural classification: " + ", ".join(results["reclassified"]),
        "",
        "0. SUMMARY STATISTICS",
        "Demographic indicators across municipalities, by census year and settlement type",
        "(n = municipalities with a defined value; cv_pct = std / mean * 100):",
        format_statistics(results["summary_statistics"], ["year", "settlement_type"]),
        "",
        "Municipal profile features (one value per municipality):",
        format_statistics(results["profile_statistics"], []),
        "",
        "1. COHORT RETENTION (2011 cohort -> same people 13 years older in 2024)",
        "Retention = estimated 2024 cohort / 2011 cohort * 100. Below 100 means the cohort shrank.",
    ]
    for group in COHORT_GROUPS:
        row = national.loc[("all", "all", group)]
        lines.append(f"Kosovo, {group}: {row.retention_pct:.1f}%")
    for group in ["children_2011_0_14", "young_adults_2011_15_29"]:
        ranked = summary.loc[
            summary["settlement_type"].eq("all") & summary["sex"].eq("all") & summary["cohort_group"].eq(group)
        ].sort_values("retention_pct")
        lines.append(f"Lowest retention, {group}:")
        lines += [f"  {row.municipality}: {row.retention_pct:.1f}%" for row in ranked.head(5).itertuples()]
        lines.append(f"Highest retention, {group}:")
        lines += [f"  {row.municipality}: {row.retention_pct:.1f}%" for row in ranked.tail(3).itertuples()]
    for settlement in ["urban", "rural"]:
        for sex in ["male", "female"]:
            row = national.loc[(settlement, sex, "young_adults_2011_15_29")]
            lines.append(
                f"Kosovo young adults, {settlement} {sex} (stable classification only): {row.retention_pct:.1f}%"
            )
    lines += [
        "",
        "2. SEX RATIO (males per 100 females) BY AGE BAND AND SETTLEMENT",
    ]
    reliable = ratios.loc[~ratios["small_base"]]
    for year in YEARS:
        for settlement in ["urban", "rural"]:
            part = reliable.loc[
                reliable["year"].eq(year) & reliable["settlement_type"].eq(settlement)
                & reliable["age_band"].eq("25-39")
            ]
            lines.append(
                f"{year} {settlement}, ages 25-39: median {part.sex_ratio.median():.1f}; "
                f"below 95: {part.sex_ratio.lt(95).sum()}; above 105: {part.sex_ratio.gt(105).sum()} "
                f"of {len(part)} municipalities"
            )
    lines += [
        "",
        "3. AGEING INSIDE MUNICIPALITIES",
        f"Median ageing index {YEARS[1]}: urban {ageing[f'ageing_index_urban_{YEARS[1]}'].median():.1f}, "
        f"rural {ageing[f'ageing_index_rural_{YEARS[1]}'].median():.1f}",
        f"Municipalities whose rural part is older than the urban part in {YEARS[1]}: "
        f"{ageing[f'rural_minus_urban_ageing_{YEARS[1]}'].gt(0).sum()} of "
        f"{ageing[f'rural_minus_urban_ageing_{YEARS[1]}'].notna().sum()}",
        "Young overall, fast rural ageing (exploratory flag):",
    ]
    flagged = ageing.loc[ageing["hidden_rural_ageing"]].sort_values("rural_ageing_change", ascending=False)
    lines += [
        f"  {row.municipality}: total ageing index {getattr(row, f'ageing_index_all_{YEARS[1]}'):.1f}, "
        f"rural change +{row.rural_ageing_change:.1f} points"
        + (" (settlement classification changed)" if row.settlement_reclassified else "")
        for row in flagged.itertuples()
    ] or ["  none"]
    lines += ["", "4. MULTIVARIATE: STRONG CORRELATIONS (|r| or |rho| >= 0.7)"]
    lines += [
        f"  {row.feature_a} ~ {row.feature_b}: r={row.pearson_r:.2f}, rho={row.spearman_rho:.2f}, n={row.n}"
        for row in pairs.loc[pairs["strong"]].itertuples()
    ] or ["  none"]
    lines += [
        "", "Children retention quartile x urbanisation tercile:",
        results["retention_by_urbanisation"].to_string(),
        "",
        "METHOD AND LIMITS",
        "Only municipalities without coverage warnings in both censuses are included.",
        "2024 cohort sizes assume ages are evenly spread inside each five-year group.",
        "Cohort change mixes emigration, internal migration, mortality and census coverage;",
        "it is an indirect indicator of emigration, not a measurement of it.",
        "Urban/rural cohort changes also reflect moves between villages and towns and reclassification;",
        "reclassified municipalities and bases below 1000 people are not ranked.",
        "Sex ratios with fewer than 1000 people of either sex are marked small_base.",
        "Urban or rural ageing and dependency ratios for parts with fewer than 1000 people are left missing.",
        "The same rule applies to every ratio and share in the summary statistics (section 0).",
        "Correlations describe 34 municipalities and do not establish causes; their robustness",
        "should be checked before conclusions are drawn.",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    results = build_exploration(*load_inputs())
    OUTPUT.mkdir(parents=True, exist_ok=True)
    matrices = {"correlation_pearson", "correlation_spearman", "retention_by_urbanisation"}
    for name, table in results.items():
        if isinstance(table, pd.DataFrame):
            table.to_csv(OUTPUT / f"{name}.csv", index=name in matrices, encoding="utf-8")
    write_report(results)
    print(REPORT.read_text(encoding="utf-8"))
    print(f"Exploration tables saved to {OUTPUT}")
    print(f"Report saved to {REPORT}")


if __name__ == "__main__":
    main()
