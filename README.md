# India Air Quality Analysis (2015-2020)

End-to-end analysis of hourly air-quality measurements from 110 CPCB monitoring stations across
26 Indian cities: raw data -> cleaned data -> national AQI -> EDA -> next-day PM2.5 forecast ->
Power BI star schema.

Everything runs inside five notebooks, in order. No scripts, no hidden pipeline.

## Data

Kaggle: [Air Quality Data in India (2015-2020)](https://www.kaggle.com/datasets/rohanrao/air-quality-data-in-india)

| file | rows | grain |
|---|---|---|
| `station_hour.csv` | 2,589,083 | one station, one hour |
| `stations.csv` | 230 | one monitoring station |

Coverage is 2015-01-01 to 2020-07-01 (2020 is Jan-Jun only). Only 26 of the 127 listed cities and
110 of the 230 listed stations actually report data.

## Pipeline

| notebook | layer | what it does |
|---|---|---|
| `01_bronze.ipynb` | bronze | load raw CSVs, fix dtypes, join station attributes, write typed Parquet + yearly partitions |
| `02_silver.ipynb` | silver | clean sensors, recompute the CPCB AQI, build hourly / station-day / city-day tables |
| `03_eda.ipynb` | analysis | 7 business questions, 7 saved figures |
| `04_features_model.ipynb` | model | lag/rolling/calendar features, 4-model comparison, saved model |
| `05_gold_powerbi.ipynb` | gold | star schema exported as CSV for Power BI |

## Results

**Cleaning** - 2,589,083 raw hourly rows -> 2,301,793 usable rows (287,290 dropped because every
pollutant was missing). 148,898 stuck-sensor values (48+ hours of one identical reading) were
removed, negatives and impossible spikes set to `NULL`.

**AQI** - recomputed from CPCB breakpoints with 24 h averaging (PM2.5, PM10) and 8 h averaging
(CO, O3). Agreement with the AQI column shipped in the dataset: **75.7% of rows within 10 AQI
points, 86.2% within 25, median absolute difference 0.9**. PM2.5 drives the index 41.7% of the
time, PM10 35.8%.

**Trends** - mean PM2.5 fell from 83.6 ug/m3 (2015) to 59.1 ug/m3 (2019). Worst cities in 2019:
Delhi 108.2, Patna 104.1, Lucknow 98.3, Gurugram 93.9. Jan-Jun 2020 vs 2019 shows the lockdown
signature: Kolkata -45%, Patna -42%, Chennai -41%, Delhi -25%, but Mumbai +10%.

**Forecast** - next-day PM2.5 per city, trained on 2015-2019, tested on Jan-Jun 2020:

| model | MAE | RMSE |
|---|---|---|
| persistence (tomorrow = today) | 13.63 | 22.41 |
| weekly naive (tomorrow = last week) | 16.80 | 27.55 |
| **HistGradientBoosting** | **12.46** | **19.36** |

R2 = 0.669 on the test period. A SARIMAX(1,1,1)(1,0,1,7) forecast for Delhi at a 30-day horizon
scores MAE 85.7 - included on purpose to show that error grows sharply with forecast horizon
(the boosting model only ever predicts one day ahead).

## Outputs

```
data/bronze/station_hour.parquet        47.4 MB, 2,589,083 x 20
data/bronze/year=YYYY/part.parquet      same rows, partitioned
data/silver/station_hour.parquet        49.6 MB, 2,301,793 x 24
data/silver/station_day.parquet          5.9 MB,   100,159 rows
data/silver/city_day.parquet             2.3 MB,    27,941 rows
data/gold/fact_city_day.csv             27,941 rows
data/gold/fact_station_day.csv         100,159 rows
data/gold/dim_city.csv                      26 rows
data/gold/dim_date.csv                   2,009 rows
models/pm25_next_day.joblib             trained gradient boosting + feature list
reports/model_comparison.csv            the table above
reports/figures/*.png                   9 figures
```

## How to run

```bash
python -m venv .venv
source .venv/Scripts/activate        # Windows Git Bash
pip install -r requirements.txt
```

Download `aqi.zip` into `data/raw/` and extract it, so that `data/raw/station_hour.csv` exists.
Then run the notebooks in numerical order with "Run All" (VS Code or Jupyter).

## Power BI dashboard

The dashboard is a ready Power BI project:

```
powerbi/IndiaAirQuality/
├── IndiaAirQuality.pbip                     open this file
├── IndiaAirQuality.SemanticModel/           model.bim: 4 tables, 8 measures, 4 relationships
└── IndiaAirQuality.Report/                  page "Overview": 10 visuals
```

It is a report-definition project (PBIP/PBIR): text files, not a compiled `.pbix`. Power BI Desktop
opens it, reads the CSV files in `data/gold/` and builds the model in memory.

**Steps**

1. Double-click `powerbi/IndiaAirQuality/IndiaAirQuality.pbip`.
2. Press **Refresh** (Home ribbon). A project file holds no data of its own, so a refresh imports the
   four gold CSVs. It takes a few seconds.
3. Save. To ship one file, use **File > Save as > Browse** and pick `.pbix`.

**Model** - four tables, star schema, relationships many-to-one on `City` and `date`:

| table | rows | role |
|---|---|---|
| `fact_city_day` | 27,941 | city-day measures + the 8 DAX measures |
| `fact_station_day` | 100,159 | station drill-down |
| `dim_city` | 26 | City, State, stations, coverage dates |
| `dim_date` | 2,009 | year / quarter / month / weekday |

Measures: `Avg AQI`, `Avg PM2.5`, `City Days`, `Unhealthy Days`, `% Unhealthy`, `Cities`, `Peak AQI`,
`Good Days`.

**Pages**

| page | visuals |
|---|---|
| Executive overview | navy banner, 5 KPI cards, daily AQI trend, AQI-band donut, top-PM2.5 bar, month seasonality, year + state slicers |
| City & state detail | City x year matrix, city scorecard, state ranking, station network |
| Key findings | 6 written findings with the headline number |

A custom theme (`StaticResources/RegisteredResources/aqiTheme.json`) sets the navy/teal palette, the
Segoe typography, rounded card borders and the light chart grid.

The CSVs are read by absolute path, so the refresh uses the files in this folder. Rebuild the model and
the visuals with `python powerbi/_gen.py` after the gold layer changes.

## Limitations

* 26 of 127 cities report data - national averages are not representative of the whole country
* Xylene is 80% missing, PM10 43% - PM10-based conclusions are weaker than PM2.5 ones
* the 2020 test set contains the COVID lockdown, a regime the model never saw in training
* latitude/longitude are not in this dataset and are left blank in `dim_city` rather than invented
