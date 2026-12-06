"""Static charts for the exploratory analysis (reads the tables written by 02_exploration.py)."""
import importlib
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap


ROOT = Path(__file__).resolve().parents[1]
EXPLORATION = ROOT / "data/processed/exploration"
FIGURES = ROOT / "results/figures"
sys.path.insert(0, str(ROOT / "phase2"))
SMALL_BASE = importlib.import_module("02_exploration").SMALL_BASE

# Validated categorical slots 1-2 (blue, orange); text inks never use series colors.
SERIES = {2011: "#257de0", 2024: "#f47230"}
SINGLE = "#257de0"
TEXT, MUTED, GRID, REFERENCE = "#191919", "#666666", "#e6e6e6", "#9c9c9c"
DIVERGING = LinearSegmentedColormap.from_list(
    "blue_gray_red", ["#1757ac", "#84b9f3", "#efefef", "#f29a9a", "#c42f30"]
)
INDICATOR_LABELS = {
    "children_share_pct": "Fëmijë 0–14 (%)",
    "older_share_pct": "Të moshuar 65+ (%)",
    "ageing_index": "Indeksi i plakjes",
    "dependency_ratio": "Raporti i varësisë",
    "working_age_sex_ratio": "Raporti gjinor 15–64",
    "total_population": "Popullsia",
}
PROFILE_LABELS = {
    "population_change_pct": "Ndryshimi i popullsisë %",
    "children_retention_pct": "Ruajtja: fëmijët 2011",
    "young_adults_retention_pct": "Ruajtja: 15–29 në 2011",
    "children_share_pct_2024": "Fëmijë 0–14 % (2024)",
    "older_share_pct_2024": "Të moshuar 65+ % (2024)",
    "dependency_ratio_2024": "Raporti i varësisë (2024)",
    "ageing_index_urban_2024": "Plakja urbane (2024)",
    "ageing_index_rural_2024": "Plakja rurale (2024)",
    "rural_ageing_change": "Ndryshimi i plakjes rurale",
    "working_age_sex_ratio_2024": "Raporti gjinor 15–64 (2024)",
    "urban_share_pct_2024": "Urbanizimi % (2024)",
}
SETTLEMENT_LABELS = {"urban": "Urban", "rural": "Rural", "all": "Total"}


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 9, "text.color": TEXT,
        "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "axes.titlesize": 10,
        "axes.titlecolor": TEXT, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "xtick.color": MUTED, "ytick.color": MUTED, "legend.frameon": False,
        "figure.dpi": 100, "savefig.dpi": 150, "savefig.bbox": "tight",
    })


def read(name, **kwargs):
    path = EXPLORATION / f"{name}.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Run phase2/02_exploration.py first: {path}")
    return pd.read_csv(path, **kwargs)


def save(figure, name, title):
    figure.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold")
    path = FIGURES / f"{name}.png"
    figure.savefig(path, facecolor="white")
    plt.close(figure)
    return path


def indicator_boxplots(indicators, comparable):
    data = indicators.loc[indicators["municipality"].isin(comparable)
                          & indicators["settlement_type"].isin(["urban", "rural"])
                          & indicators["total_population"].ge(SMALL_BASE)]
    names = [name for name in INDICATOR_LABELS if name != "total_population"]
    figure, axes = plt.subplots(1, len(names), figsize=(15, 3.8))
    for axis, name in zip(axes, names):
        positions, colors, values = [], [], []
        for i, settlement in enumerate(["urban", "rural"]):
            for j, year in enumerate(SERIES):
                part = data.loc[data["settlement_type"].eq(settlement) & data["year"].eq(year), name].dropna()
                values.append(part.to_numpy())
                positions.append(i * 2.6 + j)
                colors.append(SERIES[year])
        boxes = axis.boxplot(values, positions=positions, widths=0.7, patch_artist=True,
                             medianprops={"color": TEXT, "linewidth": 1.2},
                             flierprops={"marker": "o", "markersize": 3, "markeredgecolor": MUTED},
                             whiskerprops={"color": MUTED}, capprops={"color": MUTED})
        for patch, color in zip(boxes["boxes"], colors):
            patch.set(facecolor=color, edgecolor="white", alpha=0.85)
        axis.set_xticks([0.5, 3.1], ["Urban", "Rural"])
        axis.set_title(INDICATOR_LABELS[name])
        axis.grid(axis="x", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for color in SERIES.values()]
    figure.legend(handles, [str(year) for year in SERIES], loc="upper right", ncol=2)
    figure.tight_layout(rect=(0, 0, 1, 0.9))
    return save(figure, "01_indicator_distributions",
                "Shpërndarja e treguesve sipas komunave, urban/rural, 2011 dhe 2024 "
                f"(pjesët me mbi {SMALL_BASE} banorë)")


def retention_histograms(profile):
    columns = ["children_retention_pct", "young_adults_retention_pct", "population_change_pct"]
    figure, axes = plt.subplots(1, 3, figsize=(13, 3.6))
    for axis, column in zip(axes, columns):
        values = profile[column].dropna()
        axis.hist(values, bins=12, color=SINGLE, edgecolor="white", linewidth=2)
        reference = 0 if column == "population_change_pct" else 100
        axis.axvline(reference, color=REFERENCE, linestyle="--", linewidth=1)
        axis.axvline(values.median(), color=TEXT, linewidth=1.2)
        axis.text(values.median(), axis.get_ylim()[1] * 0.95, f" mediana {values.median():.0f}",
                  color=TEXT, va="top")
        axis.set_title(PROFILE_LABELS[column])
        axis.set_ylabel("Numri i komunave")
        axis.grid(axis="x", visible=False)
    figure.tight_layout(rect=(0, 0, 1, 0.88))
    return save(figure, "02_retention_histograms",
                "Sa nga gjeneratat e 2011 kanë mbetur më 2024 (vija e ndërprerë = pa ndryshim)")


def retention_ranking(summary):
    data = summary.loc[summary["settlement_type"].eq("all") & summary["sex"].eq("all")
                       & summary["cohort_group"].eq("young_adults_2011_15_29")].sort_values("retention_pct")
    figure, axis = plt.subplots(figsize=(8, 9))
    axis.barh(data["municipality"], data["retention_pct"], color=SINGLE, height=0.72)
    axis.axvline(100, color=REFERENCE, linestyle="--", linewidth=1)
    for y, value in enumerate(data["retention_pct"]):
        axis.text(value + 1.5, y, f"{value:.0f}%", va="center", color=MUTED, fontsize=8)
    axis.set_xlabel("Gjenerata 15–29 (2011) e mbetur si 28–42 (2024), %")
    axis.margins(y=0.01)
    axis.grid(axis="y", visible=False)
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    return save(figure, "03_young_adult_retention", "Ruajtja e të rinjve sipas komunës")


def sex_ratio_by_age(national):
    figure, axes = plt.subplots(1, 2, figsize=(12, 4), sharey=True)
    for axis, settlement in zip(axes, ["urban", "rural"]):
        for year, color in SERIES.items():
            part = national.loc[national["settlement_type"].eq(settlement) & national["year"].eq(year)]
            axis.plot(part["age_group"], part["sex_ratio"], color=color, linewidth=2,
                      marker="o", markersize=4, label=str(year))
        axis.axhline(100, color=REFERENCE, linestyle="--", linewidth=1)
        axis.set_title(SETTLEMENT_LABELS[settlement])
        axis.tick_params(axis="x", rotation=60)
        axis.set_xlabel("Grupmosha")
    axes[0].set_ylabel("Meshkuj për 100 femra")
    axes[0].legend(loc="lower left")
    figure.tight_layout(rect=(0, 0, 1, 0.9))
    return save(figure, "04_sex_ratio_by_age",
                "Raporti gjinor sipas grupmoshës, Kosova, urban dhe rural "
                "(komunat me klasifikim urban/rural të pandryshuar)")


def ageing_urban_rural(ageing):
    data = ageing
    urban, rural = data["ageing_index_urban_2024"], data["ageing_index_rural_2024"]
    valid = urban.notna() & rural.notna()
    figure, axis = plt.subplots(figsize=(7, 6))
    flagged = data["hidden_rural_ageing"] & valid
    names = ", ".join(data.loc[flagged, "municipality"])
    axis.scatter(urban[valid & ~flagged], rural[valid & ~flagged], s=40, color=SINGLE,
                 edgecolor="white", linewidth=1.5, label="Komuna")
    # Flagged names go in the legend: the four points sit too close together to label.
    axis.scatter(urban[flagged], rural[flagged], s=60, color=SERIES[2024], marker="D",
                 edgecolor="white", linewidth=1.5,
                 label=f"Të reja në total, plakje e shpejtë rurale:\n{names}")
    limit = max(urban[valid].max(), rural[valid].max()) * 1.08
    axis.plot([0, limit], [0, limit], color=REFERENCE, linestyle="--", linewidth=1)
    axis.text(limit * 0.98, limit * 0.93, "rurale = urbane", color=MUTED, ha="right")
    for row in data.loc[valid & ~flagged & (rural - urban).abs().ge(25)].itertuples():
        axis.annotate(row.municipality, (row.ageing_index_urban_2024, row.ageing_index_rural_2024),
                      xytext=(5, 3), textcoords="offset points", fontsize=8, color=TEXT)
    axis.set(xlim=(0, limit), ylim=(0, limit),
             xlabel="Indeksi i plakjes, pjesa urbane (2024)", ylabel="Indeksi i plakjes, pjesa rurale (2024)")
    axis.legend(loc="upper left")
    axis.text(0.99, 0.01, f"Pa pjesët urbane/rurale nën {SMALL_BASE} banorë", transform=axis.transAxes,
              ha="right", va="bottom", color=MUTED, fontsize=8)
    figure.tight_layout(rect=(0, 0, 1, 0.94))
    return save(figure, "05_ageing_urban_rural", "Plakja urbane kundrejt asaj rurale brenda komunave, 2024")


def correlation_heatmap(spearman):
    labels = [PROFILE_LABELS[name] for name in spearman.columns]
    values = spearman.to_numpy(dtype="float64")
    figure, axis = plt.subplots(figsize=(9, 7.5))
    image = axis.imshow(values, cmap=DIVERGING, vmin=-1, vmax=1)
    axis.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
    axis.set_yticks(range(len(labels)), labels)
    axis.grid(False)
    for i in range(len(labels)):
        for j in range(len(labels)):
            if i != j and np.isfinite(values[i, j]):
                axis.text(j, i, f"{values[i, j]:.2f}", ha="center", va="center", fontsize=7,
                          color="white" if abs(values[i, j]) >= 0.7 else TEXT)
    colorbar = figure.colorbar(image, ax=axis, shrink=0.8)
    colorbar.set_label("Spearman ρ")
    colorbar.outline.set_visible(False)
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    return save(figure, "06_correlation_heatmap", "Korrelacionet mes veçorive të komunave (Spearman, n = 33–34)")


def scatter_matrix(profile):
    columns = ["young_adults_retention_pct", "urban_share_pct_2024",
               "ageing_index_rural_2024", "working_age_sex_ratio_2024"]
    size = len(columns)
    figure, axes = plt.subplots(size, size, figsize=(10, 10))
    for i, row_name in enumerate(columns):
        for j, column_name in enumerate(columns):
            axis = axes[i, j]
            if i == j:
                # Diagonal: the variable's distribution; its count axis is not shown so the
                # row's value axis is not confused with counts.
                axis.hist(profile[row_name].dropna(), bins=10, color=SINGLE, edgecolor="white", linewidth=1.5)
                axis.grid(False)
                axis.set_yticks([])
            else:
                axis.scatter(profile[column_name], profile[row_name], s=14, color=SINGLE,
                             edgecolor="white", linewidth=0.8)
            axis.tick_params(labelsize=7)
            if i == size - 1:
                axis.set_xlabel(PROFILE_LABELS[column_name], fontsize=8)
            else:
                axis.set_xticklabels([])
            if j == 0:
                axis.set_ylabel(PROFILE_LABELS[row_name], fontsize=8)
            if i != j and j != (1 if i == 0 else 0):
                axis.set_yticklabels([])
    figure.tight_layout(rect=(0, 0, 1, 0.96))
    return save(figure, "07_scatter_matrix", "Marrëdhëniet mes katër veçorive kryesore të komunave")


def main():
    style()
    FIGURES.mkdir(parents=True, exist_ok=True)
    profile = read("municipal_profile")
    indicators = pd.read_csv(ROOT / "data/processed/analysis/demographic_indicators.csv")
    national = read("national_sex_ratio_by_age")
    paths = [
        indicator_boxplots(indicators, set(profile["municipality"])),
        retention_histograms(profile),
        retention_ranking(read("cohort_summary")),
        sex_ratio_by_age(national),
        ageing_urban_rural(read("ageing_urban_rural")),
        correlation_heatmap(read("correlation_spearman", index_col=0)),
        scatter_matrix(profile),
    ]
    for path in paths:
        print(f"Saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
