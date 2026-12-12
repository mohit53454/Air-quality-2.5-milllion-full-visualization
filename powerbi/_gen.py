"""Generate the IndiaAirQuality semantic model + a styled three-page report.

Run:  ./.venv/Scripts/python.exe powerbi/_gen.py
"""
import json
import uuid
from pathlib import Path

import pandas as pd

PROJECT = Path(__file__).resolve().parent.parent
GOLD = PROJECT / "data" / "gold"
ROOT = PROJECT / "powerbi" / "IndiaAirQuality"
MODEL = ROOT / "IndiaAirQuality.SemanticModel"
REPORT = ROOT / "IndiaAirQuality.Report"
DEF = REPORT / "definition"

SCHEMA_PBISM = "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json"
SCHEMA_PLATFORM = "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.1.0/schema.json"
SCHEMA_VISUAL = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.11.0/schema.json"

# ---------------------------------------------------------------- palette
NAVY = "#0B2545"
TEAL = "#0F766E"
INK = "#12263A"
CANVAS = "#F4F2EE"
CARD_BORDER = "#E3DFD8"
GREY = "#63707E"
WHITE = "#FFFFFF"

# CPCB band colours, official order
BANDS = [("Good", "#00B050"), ("Satisfactory", "#92D050"), ("Moderate", "#FFC000"),
         ("Poor", "#FF7E00"), ("Very Poor", "#E00000"), ("Severe", "#99004C")]

TYPES = {"object": "string", "string": "string", "int64": "int64", "float64": "double",
         "bool": "boolean", "datetime64[ns]": "dateTime"}
DATE_COLS = {"date", "first_date", "last_date"}


def m_type(dtype: str) -> str:
    return {"string": "type text", "int64": "Int64.Type", "double": "type number",
            "dateTime": "type date", "boolean": "type logical"}[dtype]


def table_def(name: str, csv: Path) -> dict:
    head = pd.read_csv(csv, nrows=200)
    cols, typed = [], []
    for col in head.columns:
        dt = "dateTime" if col in DATE_COLS else TYPES.get(str(head[col].dtype), "string")
        cols.append({"name": col, "dataType": dt, "sourceColumn": col,
                     "summarizeBy": "none" if dt in ("string", "dateTime") else "sum",
                     "lineageTag": str(uuid.uuid4())})
        typed.append(f'{{"{col}", {m_type(dt)}}}')   # one M pair: {"col", type}
    pairs = "{" + ", ".join(typed) + "}"
    expr = (f'let\n'
            f'    Source = Csv.Document(File.Contents("{csv}"), [Delimiter=",", Columns={len(head.columns)}, '
            f'Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n'
            f'    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),\n'
            f'    Typed = Table.TransformColumnTypes(Promoted, {pairs})\n'
            f'in\n'
            f'    Typed')
    return {"name": name, "lineageTag": str(uuid.uuid4()), "columns": cols,
            "partitions": [{"name": name, "mode": "import",
                            "source": {"type": "m", "expression": expr}}]}


WORST_CITY = (
    "VAR t = ADDCOLUMNS ( VALUES ( dim_city[City] ), \"@aqi\", CALCULATE ( [Avg AQI] ) )\n"
    "VAR top1 = TOPN ( 1, t, [@aqi], DESC )\n"
    "RETURN CONCATENATEX ( top1, dim_city[City] )"
)

MEASURES = [
    {"name": "Avg AQI", "expression": "AVERAGE('fact_city_day'[AQI])", "formatString": "0.0"},
    {"name": "Avg PM2.5", "expression": "AVERAGE('fact_city_day'[PM2.5])", "formatString": "0.0"},
    {"name": "City Days", "expression": "COUNTROWS('fact_city_day')", "formatString": "#,##0"},
    {"name": "Unhealthy Days",
     "expression": "CALCULATE(COUNTROWS('fact_city_day'), 'fact_city_day'[AQI] > 100)",
     "formatString": "#,##0"},
    {"name": "% Unhealthy",
     "expression": "DIVIDE([Unhealthy Days], [City Days])", "formatString": "0.0%"},
    {"name": "Cities", "expression": "DISTINCTCOUNT('fact_city_day'[City])", "formatString": "#,##0"},
    {"name": "Peak AQI", "expression": "MAX('fact_city_day'[AQI])", "formatString": "#,##0"},
    {"name": "Good Days",
     "expression": "CALCULATE(COUNTROWS('fact_city_day'), 'fact_city_day'[AQI] <= 100)",
     "formatString": "#,##0"},
    {"name": "Stations", "expression": "DISTINCTCOUNT('fact_station_day'[StationId])",
     "formatString": "#,##0"},
]


def build_model() -> dict:
    fact_city = table_def("fact_city_day", GOLD / "fact_city_day.csv")
    fact_city["measures"] = [{**m, "lineageTag": str(uuid.uuid4())} for m in MEASURES]
    station = table_def("fact_station_day", GOLD / "fact_station_day.csv")
    city = table_def("dim_city", GOLD / "dim_city.csv")
    city["columns"][0]["isKey"] = True
    date = table_def("dim_date", GOLD / "dim_date.csv")
    date["columns"][0]["isKey"] = True
    date["dataCategory"] = "Time"
    for coldef in date["columns"]:
        if coldef["name"] == "month_name":
            coldef["sortByColumn"] = "month"
    for coldef in city["columns"]:
        if coldef["name"] in ("latitude", "longitude"):
            coldef["isHidden"] = True
        if coldef["name"] in ("first_date", "last_date"):
            coldef["formatString"] = "yyyy-mm-dd"

    return {
        "name": "IndiaAirQuality",
        "compatibilityLevel": 1604,
        "model": {
            "culture": "en-US",
            "sourceQueryCulture": "en-US",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
            "tables": [fact_city, station, city, date],
            "relationships": [
                {"name": "fact_city_day_dim_city", "fromTable": "fact_city_day",
                 "fromColumn": "City", "toTable": "dim_city", "toColumn": "City"},
                {"name": "fact_city_day_dim_date", "fromTable": "fact_city_day",
                 "fromColumn": "date", "toTable": "dim_date", "toColumn": "date"},
                {"name": "fact_station_day_dim_city", "fromTable": "fact_station_day",
                 "fromColumn": "City", "toTable": "dim_city", "toColumn": "City"},
                {"name": "fact_station_day_dim_date", "fromTable": "fact_station_day",
                 "fromColumn": "date", "toTable": "dim_date", "toColumn": "date"},
            ],
            "annotations": [{"name": "PBI_QueryOrder",
                             "value": json.dumps(["fact_city_day", "fact_station_day",
                                                  "dim_city", "dim_date"])}],
        },
    }


# ------------------------------------------------------------------- theme
THEME = {
    "name": "AQI Executive.json",
    "dataColors": ["#0B2545", "#0F766E", "#C9A227", "#2F80ED", "#9B51E0",
                   "#EB5757", "#2D9CDB", "#27AE60"],
    "background": CANVAS,
    "foreground": NAVY,
    "tableAccent": TEAL,
    "textClasses": {
        "title": {"fontFace": "Segoe UI Semibold", "fontSize": 12, "color": NAVY},
        "header": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": NAVY},
        "label": {"fontFace": "Segoe UI", "fontSize": 9, "color": GREY},
        "callout": {"fontFace": "Segoe UI Light", "fontSize": 30, "color": NAVY},
    },
    "visualStyles": {
        "*": {"*": {
            "background": [{"color": {"solid": {"color": WHITE}}, "transparency": 0}],
            "border": [{"show": True, "color": {"solid": {"color": CARD_BORDER}}, "radius": 12}],
            "visualHeader": [{"show": False}],
            "title": [{"show": True, "fontColor": {"solid": {"color": NAVY}},
                       "background": {"solid": {"color": WHITE}}, "alignment": "left",
                       "fontSize": 11, "fontFamily": "Segoe UI Semibold"}],
        }},
    },
}


def write_theme() -> None:
    path = REPORT / "StaticResources" / "RegisteredResources" / "aqiTheme.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(THEME, indent=2), encoding="utf-8")

    rp = DEF / "report.json"
    report = json.loads(rp.read_text(encoding="utf-8"))
    report["themeCollection"] = {
        "customTheme": {"name": "AQI Executive.json", "type": "RegisteredResources",
                        "reportVersionAtImport": {"visual": "2.11.0", "report": "3.4.0",
                                                  "page": "2.3.1"}},
        "baseTheme": report["themeCollection"]["baseTheme"],
    }
    packages = [p for p in report["resourcePackages"] if p["name"] != "RegisteredResources"]
    packages.append({"name": "RegisteredResources", "type": "RegisteredResources",
                     "items": [{"name": "AQI Executive.json", "path": "aqiTheme.json",
                                "type": "CustomTheme"}]})
    report["resourcePackages"] = packages
    rp.write_text(json.dumps(report, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ visuals
def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def measure(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field, ref, native=None):
    return {"field": field, "queryRef": ref, "nativeQueryRef": native or ref.split(".")[-1]}


def lit(value):
    return {"expr": {"Literal": {"Value": value}}}


def fill(hex_colour):
    return {"solid": {"color": lit(f"'{hex_colour}'")}}


def scope_id(entity, prop, value):
    """Selector for one category value - the only way to colour a donut slice."""
    return {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0,
        "Left": col(entity, prop),
        "Right": {"Literal": {"Value": f"'{value}'"}}}}}]}


def container(title_text, bg=None, radius=12, padding=None, show_title=True):
    vco = {
        "background": [{"properties": {
            "show": lit("true"),
            "color": fill(bg or WHITE),
            "transparency": lit("0D"),
        }}],
        "border": [{"properties": {
            "show": lit("true"),
            "color": fill(CARD_BORDER),
            "radius": lit(f"{radius}D"),
        }}],
        "visualHeader": [{"properties": {"show": lit("false")}}],
    }
    if show_title:
        vco["title"] = [{"properties": {
            "text": lit(f"'{title_text}'"),
            "show": lit("true"),
            "fontSize": lit("11D"),
            "bold": lit("true"),
            "fontColor": fill(NAVY),
            "alignment": lit("'left'"),
        }}]
    if padding:
        vco["padding"] = [{"properties": {"top": lit(f"{padding}D"),
                                          "bottom": lit(f"{padding}D"),
                                          "left": lit(f"{padding}D"),
                                          "right": lit(f"{padding}D")}}]
    return vco


def visual(name, vtype, x, y, w, h, z, title_text, query=None, objects=None,
           sort=None, bg=None, vco=None, show_title=True, padding=None, radius=12):
    v = {"visualType": vtype}
    if query:
        v["query"] = {"queryState": query}
        if sort:
            v["query"]["sortDefinition"] = {"sort": sort}
    v["objects"] = objects or {}
    v["visualContainerObjects"] = vco if vco is not None else container(
        title_text, bg, radius, padding, show_title)
    v["drillFilterOtherVisuals"] = True
    return {"$schema": SCHEMA_VISUAL, "name": name,
            "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z},
            "visual": v}


def banner_block():
    """Navy banner: name on the left, the two filters on the right."""
    para = {"paragraphs": [
        {"textRuns": [{"value": "   AIR QUALITY INTELLIGENCE",
                       "textStyle": {"fontSize": "18pt", "fontWeight": "bold",
                                     "color": WHITE, "fontFamily": "Segoe UI Semibold"}}],
         "horizontalTextAlignment": "left"},
        {"textRuns": [{"value": "   India  |  CPCB network  |  110 stations  |  26 cities  |  2015-2020",
                       "textStyle": {"fontSize": "9pt", "color": "#AFC3D9"}}],
         "horizontalTextAlignment": "left"},
    ]}
    vco = {
        "background": [{"properties": {"show": lit("true"), "color": fill(NAVY)}}],
        "border": [{"properties": {"show": lit("false")}}],
        "visualHeader": [{"properties": {"show": lit("false")}}],
    }
    return {"$schema": SCHEMA_VISUAL, "name": "banner",
            "position": {"x": 0, "y": 0, "z": 1, "width": 1280, "height": 78, "tabOrder": 1},
            "visual": {"visualType": "textbox",
                       "objects": {"general": [{"properties": para}]},
                       "visualContainerObjects": vco, "drillFilterOtherVisuals": True}}


def kpi_card(name, meas, x, y, w, h, z, value_size="30D"):
    return visual(name, "card", x, y, w, h, z, meas,
                  query={"Values": {"projections": [
                      proj(measure("fact_city_day", meas), f"fact_city_day.{meas}")]}},
                  objects={
                      "labels": [{"properties": {
                          "fontSize": lit(value_size),
                          "fontFamily": lit("'Segoe UI Light'"),
                          "color": fill(INK)}}],
                      "categoryLabels": [{"properties": {
                          "show": lit("false")}}]})


def slicer(name, entity, prop, x, y, w, h, z):
    return visual(name, "slicer", x, y, w, h, z, "", show_title=False, radius=8,
                  query={"Values": {"projections": [proj(col(entity, prop), f"{entity}.{prop}")]}},
                  objects={"data": [{"properties": {"mode": lit("'Dropdown'")}}],
                           "header": [{"properties": {"show": lit("false")}}]})


def page_one(page_id):
    v = [banner_block()]

    # filters live in the banner, so the canvas is free for content
    v.append(slicer("filter_year", "dim_date", "year", 986, 14, 128, 50, 900))
    v.append(slicer("filter_state", "dim_city", "State", 1122, 14, 142, 50, 901))

    v.append(kpi_card("kpi_aqi", "Avg AQI", 16, 90, 300, 124, 100))
    v.append(kpi_card("kpi_pm", "Avg PM2.5", 332, 90, 300, 124, 101))
    v.append(kpi_card("kpi_unh", "% Unhealthy", 648, 90, 300, 124, 102))
    v.append(kpi_card("kpi_days", "Unhealthy Days", 964, 90, 300, 124, 103))

    v.append(visual("trend", "lineChart", 16, 226, 780, 292, 200, "Daily AQI, all 26 cities",
                    query={"Category": {"projections": [
                               proj(col("dim_date", "date"), "dim_date.date")]},
                           "Y": {"projections": [
                               proj(measure("fact_city_day", "Avg AQI"),
                                    "fact_city_day.Avg AQI", "Avg AQI")]}},
                    objects={"legend": [{"properties": {"show": lit("false")}}],
                             "categoryAxis": [{"properties": {"fontSize": lit("8D")}}],
                             "valueAxis": [{"properties": {"fontSize": lit("8D")}}],
                             "lineStyles": [{"properties": {"strokeWidth": lit("2D")}}]}))

    band_slices = [{"properties": {"fill": fill(colour)},
                    "selector": scope_id("fact_city_day", "AQI_Category", band)}
                   for band, colour in BANDS]
    v.append(visual("bands", "donutChart", 812, 226, 452, 292, 201,
                    "Share of city-days by CPCB band",
                    query={"Category": {"projections": [
                               proj(col("fact_city_day", "AQI_Category"),
                                    "fact_city_day.AQI_Category")]},
                           "Y": {"projections": [
                               proj(measure("fact_city_day", "City Days"),
                                    "fact_city_day.City Days", "City Days")]}},
                    objects={"legend": [{"properties": {"position": lit("'RightCenter'"),
                                                        "fontSize": lit("9D")}}],
                             "dataPoint": band_slices}))

    v.append(visual("leaderboard", "tableEx", 16, 534, 616, 190, 202,
                    "Leaderboard: highest PM2.5",
                    query={"Values": {"projections": [
                        proj(col("dim_city", "City"), "dim_city.City"),
                        proj(measure("fact_city_day", "Avg PM2.5"),
                             "fact_city_day.Avg PM2.5", "Avg PM2.5"),
                        proj(measure("fact_city_day", "% Unhealthy"),
                             "fact_city_day.% Unhealthy", "% Unhealthy")]}},
                    sort=[{"field": measure("fact_city_day", "Avg PM2.5"),
                           "direction": "Descending"}],
                    objects={"total": [{"properties": {"totals": lit("false")}}],
                             "columnHeaders": [{"properties": {"fontSize": lit("9D")}}],
                             "values": [{"properties": {"fontSize": lit("9D")}}]}))

    v.append(visual("season", "columnChart", 648, 534, 616, 190, 203,
                    "Season: AQI by month",
                    query={"Category": {"projections": [
                               proj(col("dim_date", "month_name"), "dim_date.month_name")]},
                           "Y": {"projections": [
                               proj(measure("fact_city_day", "Avg AQI"),
                                    "fact_city_day.Avg AQI", "Avg AQI")]}},
                    objects={"legend": [{"properties": {"show": lit("false")}}],
                             "categoryAxis": [{"properties": {"fontSize": lit("8D")}}],
                             "valueAxis": [{"properties": {"fontSize": lit("8D")}}]}))
    return v


def page_two(page_id):
    v = [banner_block()]
    v.append(visual("matrix_city_year", "pivotTable", 16, 92, 620, 300, 300,
                    "City x year: average AQI",
                    query={"Rows": {"projections": [
                               proj(col("dim_city", "City"), "dim_city.City")]},
                           "Columns": {"projections": [
                               proj(col("dim_date", "year"), "dim_date.year")]},
                           "Values": {"projections": [
                               proj(measure("fact_city_day", "Avg AQI"),
                                    "fact_city_day.Avg AQI", "Avg AQI")]}}))

    v.append(visual("scorecard", "tableEx", 648, 92, 616, 300, 301, "City scorecard",
                    query={"Values": {"projections": [
                        proj(col("dim_city", "City"), "dim_city.City"),
                        proj(col("dim_city", "State"), "dim_city.State"),
                        proj(measure("fact_city_day", "Avg AQI"), "fact_city_day.Avg AQI", "Avg AQI"),
                        proj(measure("fact_city_day", "Avg PM2.5"), "fact_city_day.Avg PM2.5", "Avg PM2.5"),
                        proj(measure("fact_city_day", "% Unhealthy"), "fact_city_day.% Unhealthy", "% Unhealthy"),
                        proj(measure("fact_city_day", "Peak AQI"), "fact_city_day.Peak AQI", "Peak AQI")]}},
                    sort=[{"field": measure("fact_city_day", "Avg AQI"), "direction": "Descending"}],
                    objects={"total": [{"properties": {"totals": lit("false")}}]}))

    v.append(visual("state_rank", "barChart", 16, 404, 620, 300, 302, "State ranking by average AQI",
                    query={"Category": {"projections": [
                               proj(col("dim_city", "State"), "dim_city.State")]},
                           "Y": {"projections": [
                               proj(measure("fact_city_day", "Avg AQI"),
                                    "fact_city_day.Avg AQI", "Avg AQI")]}},
                    sort=[{"field": measure("fact_city_day", "Avg AQI"), "direction": "Descending"}],
                    objects={"legend": [{"properties": {"show": lit("false")}}],
                             "categoryAxis": [{"properties": {"fontSize": lit("8D")}}]}))

    v.append(visual("city_table", "tableEx", 648, 404, 616, 300, 303, "Station network",
                    query={"Values": {"projections": [
                        proj(col("dim_city", "City"), "dim_city.City"),
                        proj(col("dim_city", "n_stations"), "dim_city.n_stations"),
                        proj(col("dim_city", "first_date"), "dim_city.first_date"),
                        proj(col("dim_city", "last_date"), "dim_city.last_date")]}},
                    objects={"total": [{"properties": {"totals": lit("false")}}]}))
    return v


def insight(name, big, text, x, y, w, h, z, accent=TEAL):
    para = {"paragraphs": [
        {"textRuns": [{"value": big, "textStyle": {"fontSize": "26pt", "fontWeight": "bold",
                                                   "color": accent,
                                                   "fontFamily": "Segoe UI Light"}}],
         "horizontalTextAlignment": "left"},
        {"textRuns": [{"value": text, "textStyle": {"fontSize": "10pt", "color": GREY}}],
         "horizontalTextAlignment": "left"},
    ]}
    return visual(name, "textbox", x, y, w, h, z, "",
                  objects={"general": [{"properties": para}]}, show_title=False)


FINDINGS = [
    ("2.59 M", "hourly readings cleaned into 2.3 M usable rows. 287 k fully empty rows dropped.", TEAL),
    ("84 to 59", "mean PM2.5 in ug/m3 fell from 2015 to 2019: a 29% drop across 26 cities.", NAVY),
    ("108", "Delhi mean AQI in 2019, the worst of the network. Patna 104, Lucknow 98.", "#B03A2E"),
    ("-25%", "Delhi AQI, Jan-Jun 2020 vs 2019. Kolkata -45%, Patna -42%, Chennai -41%.", TEAL),
    ("75.7%", "of 1.99 M city-days match the shipped CPCB AQI within 10 points.", NAVY),
    ("12.46", "MAE of the next-day PM2.5 model. Persistence scores 13.63 on the same test.", "#B7791F"),
]


def page_three(page_id):
    v = [banner_block()]
    box_w, box_h = 400, 150
    for i, (big, text, accent) in enumerate(FINDINGS):
        x = 16 + (i % 3) * (box_w + 16)
        y = 108 + (i // 3) * (box_h + 18)
        v.append(insight(f"finding_{i+1}", big, text, x, y, box_w, box_h, 400 + i, accent))
    return v


# ------------------------------------------------------------------- output
def write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def fix_shell() -> None:
    """Power BI Desktop drops $schema from these two files on save - put it back."""
    shell = {
        ROOT / "IndiaAirQuality.pbip":
            "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        REPORT / "definition.pbir":
            "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    }
    for path, schema in shell.items():
        data = json.loads(path.read_text(encoding="utf-8"))
        data.pop("$schema", None)
        path.write_text(json.dumps({"$schema": schema, **data}, indent=2), encoding="utf-8")


def write_pages() -> None:
    pages_file = DEF / "pages" / "pages.json"
    pages = json.loads(pages_file.read_text(encoding="utf-8"))
    first = pages["pageOrder"][0]
    second = "p2city00000000000000001"
    third = "p3findings0000000000001"

    page1 = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
             "name": first, "displayName": "Executive overview", "displayOption": "FitToPage",
             "height": 720, "width": 1280}
    page2 = dict(page1, name=second, displayName="City & state detail")
    page3 = dict(page1, name=third, displayName="Key findings")

    write(DEF / "pages" / first / "page.json", page1)
    write(DEF / "pages" / second / "page.json", page2)
    write(DEF / "pages" / third / "page.json", page3)
    pages = {"$schema": pages["$schema"], "pageOrder": [first, second, third],
             "activePageName": first}
    write(pages_file, pages)

    # wipe old visuals so renamed ones do not linger
    for page_id in (first, second, third):
        vdir = DEF / "pages" / page_id / "visuals"
        if vdir.exists():
            for child in vdir.iterdir():
                for f in sorted(child.rglob("*"), reverse=True):
                    f.unlink() if f.is_file() else f.rmdir()
                child.rmdir()

    for page_id, visuals in ((first, page_one(first)), (second, page_two(second)),
                             (third, page_three(third))):
        for v in visuals:
            write(DEF / "pages" / page_id / "visuals" / v["name"] / "visual.json", v)

    return [first, second, third]


def main() -> None:
    write(MODEL / "definition.pbism", {"$schema": SCHEMA_PBISM, "version": "4.0"})
    write(MODEL / ".platform", {"$schema": SCHEMA_PLATFORM,
                                "metadata": {"type": "SemanticModel", "displayName": "IndiaAirQuality"},
                                "config": {"version": "2.0", "logicalId": str(uuid.uuid4())}})
    # Power BI Desktop stores the model as TMDL once it saves the project.
    # A PBIP must not contain both TMSL (model.bim) and TMDL, or Desktop refuses to open it.
    if (MODEL / "definition").is_dir():
        print("model.bim skipped: TMDL definition/ already present")
    else:
        write(MODEL / "model.bim", build_model())
    write_theme()
    fix_shell()
    pages = write_pages()
    print("pages:", pages)
    print("page1:", len(page_one(pages[0])), "page2:", len(page_two(pages[1])),
          "page3:", len(page_three(pages[2])))


if __name__ == "__main__":
    main()
