"""Build the Power BI project (PBIP): data model, DAX measures and the four report pages.

Run again after cloning or moving the repository: the model stores the absolute data folder.
Close the dashboard in Power BI first; changes made by hand in the PBIP files are overwritten.
"""
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/processed"
OUTPUT = ROOT / "phase3/powerbi"
NAME = "Profilet_e_komunave"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
SOURCES = [
    "analysis/population_analysis_ready.csv",
    "exploration/cohort_summary.csv",
    "exploration/municipal_profile.csv",
]
LINKS = [
    ("Të dhënat: ASKdata", "https://askdata.rks-gov.net/pxweb/sq/ASKdata/ASKdata__Census%20population__1_Demographic_Characteristics/census2024_13.px/"),
    ("Agjencia e Statistikave", "https://ask.rks-gov.net/"),
    ("Kodi në GitHub", "https://github.com/ElmaShabani/PVDH_Profilet_e_komunave_te_Kosoves"),
    ("Dokumentacioni i Power BI", "https://learn.microsoft.com/en-us/power-bi/visuals/power-bi-visualization-types-for-reports-and-q-and-a"),
]

# One color pair per concept, so a color never means two things.
YEAR_COLORS = {2011: "#257de0", 2024: "#f47230"}
SEX_COLORS = {"Femra": "#e87ba4", "Meshkuj": "#4a3aa7"}
SETTLEMENT_COLORS = {"Urban": "#8f4fb8", "Rural": "#0f8a5f"}
LOSS, GAIN = "#c42f30", "#1757ac"
TEXT, MUTED, GRID, PAGE = "#191919", "#666666", "#e6e6e6", "#f5f6f8"


# ---------- Semantic model ----------

def csv_steps(path):
    relative = path.replace("/", "\\")
    return [
        f'    Burimi = Csv.Document(File.Contents(DataFolder & "\\{relative}"), [Delimiter=",", Encoding=65001]),',
        "    Titujt = Table.PromoteHeaders(Burimi, [PromoteAllScalars=true]),",
    ]


KOMUNAT_M = [
    "let",
    *csv_steps(SOURCES[2]),
    '    Zgjedhja = Table.SelectColumns(Titujt, {"municipality"}),',
    '    Riemertimi = Table.RenameColumns(Zgjedhja, {{"municipality", "Komuna"}}),',
    '    Tipet = Table.TransformColumnTypes(Riemertimi, {{"Komuna", type text}})',
    "in",
    "    Tipet",
]
POPULLSIA_M = [
    "let",
    *csv_steps(SOURCES[0]),
    "    // Only municipalities enumerated in both censuses (excludes the four northern ones).",
    "    Te_krahasueshme = List.Buffer(Komunat[Komuna]),",
    "    Filtrimi = Table.SelectRows(Titujt, each List.Contains(Te_krahasueshme, [municipality])),",
    '    Vendbanimi = Table.AddColumn(Filtrimi, "Vendbanimi", each if [settlement_type] = "urban" then "Urban" else "Rural", type text),',
    '    Gjinia = Table.AddColumn(Vendbanimi, "Gjinia", each if [sex] = "female" then "Femra" else "Meshkuj", type text),',
    '    Renditja = Table.AddColumn(Gjinia, "MoshaNr", each Number.FromText(Text.Select(Text.BeforeDelimiter([age_group], "-"), {"0".."9"})), Int64.Type),',
    '    Riemertimi = Table.RenameColumns(Renditja, {{"municipality", "Komuna"}, {"year", "Viti"}, {"age_group", "Grupmosha"}, {"age_band", "Grupi i madh"}, {"population", "Popullsia"}}),',
    '    Zgjedhja = Table.SelectColumns(Riemertimi, {"Komuna", "Viti", "Vendbanimi", "Gjinia", "Grupmosha", "MoshaNr", "Grupi i madh", "Popullsia"}),',
    '    Tipet = Table.TransformColumnTypes(Zgjedhja, {{"Komuna", type text}, {"Viti", Int64.Type}, {"Grupmosha", type text}, {"Grupi i madh", type text}, {"Popullsia", type number}}, "en-US")',
    "in",
    "    Tipet",
]
GJENERATAT_M = [
    "let",
    *csv_steps(SOURCES[1]),
    '    Totali = Table.SelectRows(Titujt, each [settlement_type] = "all"),',
    '    Gjenerata = Table.AddColumn(Totali, "Gjenerata", each if [cohort_group] = "children_2011_0_14" then "0–14 vjeç në 2011" else if [cohort_group] = "young_adults_2011_15_29" then "15–29 vjeç në 2011" else "30–49 vjeç në 2011", type text),',
    '    Gjinia = Table.AddColumn(Gjenerata, "Gjinia", each if [sex] = "female" then "Femra" else if [sex] = "male" then "Meshkuj" else "Gjithsej", type text),',
    '    Riemertimi = Table.RenameColumns(Gjinia, {{"municipality", "Komuna"}, {"population_2011", "Gjenerata 2011"}, {"population_2024_estimated", "Gjenerata 2024"}}),',
    '    Zgjedhja = Table.SelectColumns(Riemertimi, {"Komuna", "Gjenerata", "Gjinia", "Gjenerata 2011", "Gjenerata 2024"}),',
    '    Tipet = Table.TransformColumnTypes(Zgjedhja, {{"Komuna", type text}, {"Gjenerata 2011", type number}, {"Gjenerata 2024", type number}}, "en-US")',
    "in",
    "    Tipet",
]


def retention(sex):
    return (f'CALCULATE(DIVIDE(SUM(Gjeneratat[Gjenerata 2024]), SUM(Gjeneratat[Gjenerata 2011])), '
            f'Gjeneratat[Gjinia] = "{sex}")')


def share_2024(condition):
    return f"DIVIDE(CALCULATE([Banorë], Popullsia[Viti] = 2024, {condition}), [Banorë 2024])"


COUNT, PERCENT, SIGNED = "#,0", "0.0%", "+0.0%;-0.0%;0.0%"
MEASURES = [
    ("Banorë", "SUM(Popullsia[Popullsia])", COUNT),
    ("Banorë 2011", "CALCULATE([Banorë], Popullsia[Viti] = 2011)", COUNT),
    ("Banorë 2024", "CALCULATE([Banorë], Popullsia[Viti] = 2024)", COUNT),
    ("Ndryshimi %", "DIVIDE([Banorë 2024] - [Banorë 2011], [Banorë 2011])", SIGNED),
    ("Femra", 'CALCULATE([Banorë], Popullsia[Gjinia] = "Femra")', "#,0;#,0"),
    ("Meshkuj", '-CALCULATE([Banorë], Popullsia[Gjinia] = "Meshkuj")', "#,0;#,0"),
    ("Meshkuj për 100 femra", "DIVIDE(-[Meshkuj], [Femra]) * 100", "0.0"),
    ("Ruajtja %", retention("Gjithsej"), PERCENT),
    ("Ruajtja femra %", retention("Femra"), PERCENT),
    ("Ruajtja meshkuj %", retention("Meshkuj"), PERCENT),
    ("Ruajtja 15–29 %", 'CALCULATE([Ruajtja %], Gjeneratat[Gjenerata] = "15–29 vjeç në 2011")', PERCENT),
    ("Fëmijë 0–14 %", share_2024('Popullsia[Grupi i madh] = "0-14"'), PERCENT),
    ("Të moshuar 65+ %", share_2024('Popullsia[Grupi i madh] = "65+"'), PERCENT),
    ("Urbane %", share_2024('Popullsia[Vendbanimi] = "Urban"') + " + 0", PERCENT),
    ("Ngjyra e ndryshimit", f'IF([Ndryshimi %] < 0, "{LOSS}", "{GAIN}")', None),
]


def table(name, columns, expression, measures=()):
    result = {
        "name": name,
        "columns": columns,
        "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": expression}}],
    }
    if measures:
        result["measures"] = [
            {"name": label, "expression": dax, **({"formatString": fmt} if fmt else {"isHidden": True})}
            for label, dax, fmt in measures
        ]
    return result


def column(name, data_type="string", **extra):
    return {"name": name, "dataType": data_type, "sourceColumn": name, "summarizeBy": "none", **extra}


def model():
    return {
        "compatibilityLevel": 1567,
        "model": {
            "culture": "en-US",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "sourceQueryCulture": "en-US",
            "expressions": [{
                "name": "DataFolder", "kind": "m",
                "expression": f'"{DATA}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
            }],
            "tables": [
                table("Komunat", [column("Komuna", isKey=True)], KOMUNAT_M),
                table("Popullsia", [
                    column("Komuna", isHidden=True), column("Viti", "int64"), column("Vendbanimi"),
                    column("Gjinia"), column("Grupmosha", sortByColumn="MoshaNr"),
                    column("MoshaNr", "int64", isHidden=True), column("Grupi i madh"),
                    column("Popullsia", "double", isHidden=True),
                ], POPULLSIA_M, MEASURES),
                table("Gjeneratat", [
                    column("Komuna", isHidden=True), column("Gjenerata"), column("Gjinia"),
                    column("Gjenerata 2011", "double", isHidden=True),
                    column("Gjenerata 2024", "double", isHidden=True),
                ], GJENERATAT_M),
            ],
            "relationships": [
                {"name": f"{source}_Komunat", "fromTable": source, "fromColumn": "Komuna",
                 "toTable": "Komunat", "toColumn": "Komuna"}
                for source in ("Popullsia", "Gjeneratat")
            ],
            "annotations": [{"name": "__PBI_TimeIntelligenceEnabled", "value": "0"}],
        },
    }


# ---------- Report building blocks ----------

def literal(value):
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, str):
        text = "'" + value.replace("'", "''") + "'"
    else:
        text = f"{value}D"
    return {"expr": {"Literal": {"Value": text}}}


def color(value):
    return {"solid": {"color": literal(value)}}


def properties(selector=None, **values):
    item = {"properties": {
        key: value if isinstance(value, dict) else literal(value) for key, value in values.items()
    }}
    if selector:
        item["selector"] = selector
    return item


def col(table_name, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table_name}}, "Property": name}}


def measure(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "Popullsia"}}, "Property": name}}


KOMUNA = col("Komunat", "Komuna")


def projection(field, label=None):
    kind = next(iter(field))
    entity = field[kind]["Expression"]["SourceRef"]["Entity"]
    name = field[kind]["Property"]
    item = {"field": field, "queryRef": f"{entity}.{name}", "nativeQueryRef": name}
    if label:
        item["displayName"] = label
    return item


def visual(name, kind, box, roles=None, title=None, subtitle=None, objects=None, sort=None, frame=True, container=None):
    x, y, width, height = box
    body = {"visualType": kind}
    if roles:
        body["query"] = {"queryState": {
            role: {"projections": [item if "field" in item else projection(item) for item in items]}
            for role, items in roles.items()
        }}
        if sort:
            field, direction = sort
            body["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": False}
    if objects:
        body["objects"] = objects
    look = {
        "title": [properties(show=bool(title), **({"text": title, "fontSize": 11, "bold": True, "fontColor": color(TEXT), "titleWrap": True} if title else {}))],
        "background": [properties(show=frame, **({"color": color("#ffffff"), "transparency": 0} if frame else {}))],
        "border": [properties(show=frame, **({"color": color(GRID), "radius": 6} if frame else {}))],
    }
    if subtitle:
        look["subTitle"] = [properties(show=True, text=subtitle, fontSize=9, fontColor=color(MUTED), titleWrap=True)]
    body["visualContainerObjects"] = {**look, **(container or {})}
    body["drillFilterOtherVisuals"] = True
    return {
        "$schema": SCHEMA + "item/report/definition/visualContainer/2.0.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": 0, "width": width, "height": height, "tabOrder": 0},
        "visual": body,
    }


def text(name, box, value, size=9, bold=False, ink=MUTED):
    style = {"fontSize": f"{size}pt", "color": ink, **({"fontWeight": "bold"} if bold else {})}
    paragraphs = [{"textRuns": [{"value": value, "textStyle": style}]}]
    return visual(name, "textbox", box, objects={"general": [{"properties": {"paragraphs": paragraphs}}]}, frame=False)


def card(name, box, field, title):
    return visual(name, "card", box, {"Values": [field]}, title=title, objects={
        "labels": [properties(fontSize=24, color=color(TEXT), labelDisplayUnits=1)],
        "categoryLabels": [properties(show=False)],
    })


def slicer(name, box, field, title, default=None, dropdown=False):
    objects = {
        "data": [properties(mode="Dropdown" if dropdown else "Basic")],
        "header": [properties(show=False)],
        "selection": [properties(strictSingleSelect=True) if default is not None else properties(singleSelect=False)],
    }
    if not dropdown:
        objects["general"] = [properties(orientation=1)]
    if default is not None:
        entity = field["Column"]["Expression"]["SourceRef"]["Entity"]
        value = f"{default}L" if isinstance(default, int) else f"'{default}'"
        source = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": field["Column"]["Property"]}}
        objects.setdefault("general", [{"properties": {}}])[0]["properties"]["filter"] = {"filter": {
            "Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [source], "Values": [[{"Literal": {"Value": value}}]]}}}],
        }}
    return visual(name, "slicer", box, {"Values": [field]}, title=title, objects=objects)


def link(name, box, label, url):
    default = {"id": "default"}
    return visual(name, "actionButton", box, objects={
        "icon": [properties(show=False), properties(default, shapeType="blank")],
        "outline": [properties(show=False)],
        "fill": [properties(show=True), properties(default, fillColor=color("#e8f1fc"), transparency=0)],
        "text": [properties(show=True), properties(default, text=label, fontColor=color("#1757ac"), fontSize=10, bold=True)],
    }, frame=False, container={"visualLink": [properties(show=True, type="WebUrl", webUrl=url)]})


def axis(show_title=False, **values):
    return [properties(show=True, showAxisTitle=show_title, labelColor=color(MUTED), fontSize=9, **values)]


def labels(**values):
    return [properties(show=True, fontSize=9, color=color(TEXT), **values)]


def by_value(field, value):
    """Selector for one series of a legend column."""
    literal_text = f"{value}L" if isinstance(value, int) else f"'{value}'"
    return {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": field, "Right": {"Literal": {"Value": literal_text}},
    }}}]}


def series_colors(field, colors):
    return [properties(by_value(field, value), fill=color(ink)) for value, ink in colors.items()]


EACH_POINT = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}


def gradient(field, low, high, middle=None):
    """Color scale; `middle` is the value shown in white on a diverging scale."""
    stop = lambda value: {"color": {"Literal": {"Value": f"'{value}'"}}}
    stops = {"min": stop(low), "max": stop(high)}
    if middle is not None:
        stops["mid"] = {**stop("#ffffff"), "value": {"Literal": {"Value": f"{middle}D"}}}
    return {"solid": {"color": {"expr": {"FillRule": {"Input": field, "FillRule": {f"linearGradient{len(stops)}": {
        **stops,
        "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'asZero'"}}},
    }}}}}}}


LEGEND = [properties(show=True, position="Top", showTitle=False, labelColor=color(MUTED), fontSize=9)]
NO_GRID_VALUE = axis(gridlineShow=False)
COMPACT_ROWS = axis(preferredCategoryWidth=12, innerPadding=25, maxMarginFactor=40)


# ---------- Pages ----------

def overview():
    year = col("Popullsia", "Viti")
    settlement = col("Popullsia", "Vendbanimi")
    button_width = 300
    return [
        text("titulli", (16, 2, 900, 48), "Profilet e komunave të Kosovës, 2011–2024", 20, True, TEXT),
        text("shenimi", (16, 46, 900, 28), "34 komuna të regjistruara në të dy vitet. Katër komunat veriore nuk përfshihen, sepse nuk u regjistruan më 2011."),
        slicer("filtri_komuna", (1000, 10, 264, 64), KOMUNA, "Komuna", dropdown=True),
        card("k1", (16, 82, 170, 88), measure("Banorë 2011"), "Banorë 2011"),
        card("k2", (194, 82, 170, 88), measure("Banorë 2024"), "Banorë 2024"),
        card("k3", (372, 82, 170, 88), measure("Ndryshimi %"), "Ndryshimi 2011–2024"),
        card("k4", (550, 82, 190, 88), measure("Ruajtja 15–29 %"), "Ruajtja e të rinjve 15–29"),
        visual("popullsia", "columnChart", (16, 178, 724, 480),
               {"Category": [year], "Y": [measure("Banorë")], "Series": [settlement]},
               "Popullsia sipas vitit dhe vendbanimit",
               "Një pjesë e rritjes urbane vjen nga 8 komuna që më 2011 nuk kishin popullsi urbane të klasifikuar.",
               {"categoryAxis": axis(axisType="Categorical"), "valueAxis": axis(labelDisplayUnits=1), "legend": LEGEND,
                "labels": [properties(show=True, fontSize=10, labelDisplayUnits=1, color=color("#ffffff"))],
                "dataPoint": series_colors(settlement, SETTLEMENT_COLORS)}),
        visual("ndryshimi", "clusteredBarChart", (748, 82, 516, 576),
               {"Category": [KOMUNA], "Y": [measure("Ndryshimi %")]},
               "Ndryshimi i popullsisë sipas komunës", "E kuqe: rënie. Blu: rritje.",
               {"categoryAxis": COMPACT_ROWS, "valueAxis": NO_GRID_VALUE, "labels": labels(),
                "dataPoint": [properties(EACH_POINT, fill={"solid": {"color": {"expr": measure("Ngjyra e ndryshimit")}}})]},
               (measure("Ndryshimi %"), "Ascending")),
        *[link(f"vegza{i + 1}", (16 + i * (button_width + 16), 670, button_width, 36), label, url)
          for i, (label, url) in enumerate(LINKS)],
    ], []


def structure():
    year, age = col("Popullsia", "Viti"), col("Popullsia", "Grupmosha")
    return [
        text("titulli", (16, 2, 900, 48), "Struktura demografike", 20, True, TEXT),
        slicer("filtri_viti", (16, 54, 260, 76), year, "Viti", default=2024),
        slicer("filtri_vendbanimi", (284, 54, 300, 76), col("Popullsia", "Vendbanimi"), "Vendbanimi"),
        slicer("filtri_komuna", (592, 54, 264, 76), KOMUNA, "Komuna", dropdown=True),
        visual("piramida", "barChart", (16, 138, 620, 566),
               {"Category": [age], "Y": [measure("Meshkuj"), measure("Femra")]},
               "Piramida e moshave", "Numri i banorëve sipas grupmoshës dhe gjinisë për vitin e zgjedhur.",
               {"categoryAxis": axis(innerPadding=15), "valueAxis": axis(labelDisplayUnits=1), "legend": LEGEND,
                "dataPoint": [properties({"metadata": f"Popullsia.{name}"}, fill=color(ink)) for name, ink in SEX_COLORS.items()]},
               (age, "Descending")),
        visual("raporti_gjinor", "lineChart", (644, 138, 620, 566),
               {"Category": [age], "Y": [measure("Meshkuj për 100 femra")], "Series": [year]},
               "Meshkuj për 100 femra sipas grupmoshës",
               "Nën 100 ka më shumë femra. Te komunat e vogla raporti luhatet shumë.",
               {"categoryAxis": axis(), "valueAxis": axis(), "legend": LEGEND,
                "lineStyles": [properties(strokeWidth=2, showMarker=True, markerSize=6)],
                "dataPoint": series_colors(year, YEAR_COLORS)}),
    ], [("filtri_viti", "raporti_gjinor")]


def generations():
    generation = col("Gjeneratat", "Gjenerata")
    return [
        text("titulli", (16, 2, 1000, 48), "Ruajtja e gjeneratave, 2011 → 2024", 20, True, TEXT),
        text("shenimi", (16, 46, 1248, 28), "Ruajtja = madhësia e vlerësuar e gjeneratës në 2024 / madhësia në 2011. Përfshin migrimin, vdekshmërinë dhe mbulimin e regjistrimit, prandaj nuk mat drejtpërdrejt emigrimin."),
        slicer("filtri_gjenerata", (16, 82, 592, 76), generation, "Gjenerata", default="15–29 vjeç në 2011"),
        visual("sipas_gjinise", "clusteredColumnChart", (16, 166, 592, 538),
               {"Category": [generation], "Y": [projection(measure("Ruajtja femra %"), "Femra"), projection(measure("Ruajtja meshkuj %"), "Meshkuj")]},
               "Ruajtja sipas gjeneratës dhe gjinisë", "Kliko një komunë në të djathtë për ta filtruar.",
               {"categoryAxis": axis(), "valueAxis": axis(start=0), "legend": LEGEND, "labels": labels(),
                "dataPoint": [properties({"metadata": f"Popullsia.Ruajtja {name.lower()} %"}, fill=color(ink)) for name, ink in SEX_COLORS.items()]},
               (generation, "Ascending")),
        visual("sipas_komunes", "clusteredBarChart", (616, 82, 648, 622),
               {"Category": [KOMUNA], "Y": [measure("Ruajtja %")]},
               "Ruajtja sipas komunës për gjeneratën e zgjedhur", "Nga ruajtja më e ulët te më e larta.",
               {"categoryAxis": COMPACT_ROWS, "valueAxis": axis(start=0, gridlineShow=False), "labels": labels(),
                "dataPoint": [properties(fill=color(YEAR_COLORS[2011]))]},
               (measure("Ruajtja %"), "Ascending")),
    ], [("filtri_gjenerata", "sipas_gjinise")]


def multidimensional():
    children, older, urban = measure("Fëmijë 0–14 %"), measure("Të moshuar 65+ %"), measure("Urbane %")
    heat = [
        ("Ndryshimi %", "#f29a9a", "#84b9f3", 0), ("Ruajtja 15–29 %", "#f29a9a", "#84b9f3", 1),
        ("Fëmijë 0–14 %", "#ffffff", "#84b9f3", None), ("Të moshuar 65+ %", "#ffffff", "#84b9f3", None),
        ("Urbane %", "#ffffff", "#84b9f3", None),
    ]
    return [
        text("titulli", (16, 2, 1000, 48), "Vizualizimi shumëdimensional", 20, True, TEXT),
        visual("flluskat", "scatterChart", (16, 54, 620, 650),
               {"Category": [KOMUNA], "X": [children], "Y": [older], "Size": [measure("Banorë 2024")],
                "Tooltips": [urban, measure("Ndryshimi %")]},
               "Katër dimensione për çdo komunë, 2024",
               "X: fëmijë 0–14. Y: të moshuar 65+. Madhësia: banorët. Ngjyra: sa më e errët, aq më urbane.",
               {"categoryAxis": axis(True, start=0.14, end=0.28), "valueAxis": axis(True), "legend": [properties(show=False)],
                "categoryLabels": [properties(show=True, fontSize=8, color=color(TEXT))],
                "bubbles": [properties(bubbleSize=-20)],
                "dataPoint": [properties(EACH_POINT, fill=gradient(urban, "#b9d6f8", "#0d3a78"))]}),
        visual("harta_e_nxehtesise", "tableEx", (644, 54, 620, 650),
               {"Values": [KOMUNA, *[measure(name) for name, *_ in heat]]},
               "Profili i komunave", "E kuqe: humbje. Blu: rritje ose përqindje më e lartë. Kliko titullin e kolonës për renditje.",
               {"values": [properties(fontSize=9, fontColorPrimary=color(TEXT), fontColorSecondary=color(TEXT),
                                      backColorPrimary=color("#ffffff"), backColorSecondary=color("#ffffff")),
                           *[properties({**EACH_POINT, "metadata": f"Popullsia.{name}"}, backColor=gradient(measure(name), low, high, middle))
                             for name, low, high, middle in heat]],
                "columnHeaders": [properties(fontSize=9, bold=True, wordWrap=True)],
                "total": [properties(totals=False)]},
               (measure("Ndryshimi %"), "Ascending")),
    ], []


PAGES = [
    ("permbledhje", "Përmbledhje", overview),
    ("struktura", "Struktura", structure),
    ("gjeneratat", "Gjeneratat", generations),
    ("shumedimensionale", "Shumëdimensionale", multidimensional),
]
THEME = {
    "name": "Profilet", "dataColors": ["#257de0", "#f47230", "#1baf7a", "#4a3aa7", "#e87ba4", "#4a5568"],
    "background": "#ffffff", "foreground": TEXT, "tableAccent": "#257de0",
}


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    missing = [name for name in SOURCES if not (DATA / name).is_file()]
    if missing:
        raise SystemExit(f"Run run_phase1.py (2011 and 2024) and run_phase2.py first. Missing: {', '.join(missing)}")

    model_dir, report_dir = OUTPUT / f"{NAME}.SemanticModel", OUTPUT / f"{NAME}.Report"
    definition = report_dir / "definition"
    if definition.is_dir():
        shutil.rmtree(definition)

    write(OUTPUT / f"{NAME}.pbip", {
        "$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True},
    })
    write(model_dir / "definition.pbism", {"version": "1.0", "settings": {}})
    write(model_dir / "model.bim", model())
    write(report_dir / "definition.pbir", {
        "$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
    })
    write(report_dir / "StaticResources/RegisteredResources/tema.json", THEME)
    base = SCHEMA + "item/report/definition/"
    write(definition / "version.json", {"$schema": base + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write(definition / "report.json", {
        "$schema": base + "report/1.3.0/schema.json",
        "themeCollection": {"customTheme": {"name": "tema.json", "reportVersionAtImport": "5.61", "type": "RegisteredResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "tema.json", "path": "tema.json", "type": "CustomTheme"}]}],
    })
    write(definition / "pages/pages.json", {
        "$schema": base + "pagesMetadata/1.0.0/schema.json",
        "pageOrder": [page for page, _, _ in PAGES], "activePageName": PAGES[0][0],
    })
    for page, label, build in PAGES:
        visuals, unfiltered = build()
        write(definition / f"pages/{page}/page.json", {
            "$schema": base + "page/2.0.0/schema.json", "name": page, "displayName": label,
            "displayOption": "FitToPage", "height": 720, "width": 1280,
            "objects": {"background": [properties(color=color(PAGE), transparency=0)]},
            **({"visualInteractions": [{"source": a, "target": b, "type": "NoFilter"} for a, b in unfiltered]} if unfiltered else {}),
        })
        for order, item in enumerate(visuals):
            item["position"].update(z=order * 1000, tabOrder=order * 1000)
            write(definition / f"pages/{page}/visuals/{item['name']}/visual.json", item)
    print(f"Built: {OUTPUT / (NAME + '.pbip')}")


if __name__ == "__main__":
    main()
