# Seoul Bike Digital Twin — Desktop App

**Source of requirements:** `Final/application_proposal.md` in `hazidoni/University---Digital-Twins`.

## Implemented

All use cases of `Final/application_proposal.md` are implemented (one tab per use case, UC7 is a button on every tab):

- **UC1 Annual Statistics:** full available period or one calendar year; total, mean per observed hour, busiest month and monthly bar chart. Missing months are not drawn as zero.
- **UC2 Monthly Statistics:** one `YYYY-MM`; total, mean, busiest day and daily bar chart.
- **UC3 Weekly Statistics:** one ISO week (Monday–Sunday); 7-day bar chart where days without observations are shown as "(no data)", not zero. Incomplete boundary weeks are marked.
- **UC4 Seasonal Comparison:** total, average per observed hour and observed hours for Winter/Spring/Summer/Autumn (original `Seasons` column). The chart compares averages; the table shows all three values and highlights the highest-demand season.
- **UC5 Future Forecast:** 24/48/72 hours, Open-Meteo Forecast API weather (temperature, humidity, precipitation, wind, cloud cover, `Asia/Seoul`). Models: Week 5 Calibrated, Week 6 Calibrated + Cloud, B1 Direct AI, B3 Hybrid AI, trained on all rows of the loaded CSV. The forecast is recursive: each hour's prediction is the lag input of the next hour. The first lags are the historical median rentals for those hours of the day (stated in the UI). Labeled **unvalidated future estimate**; an API error is shown as text and nothing is drawn.
- **UC6 Model Comparison:** Week 5 Calibrated vs B1 Direct AI vs B3 Baseline vs B3 Hybrid AI on the 15–28 October 2018 holdout (see below).
- **UC7 Export CSV:** every tab has an **Export CSV** button that saves the currently displayed result (statistics table, forecast table, hourly comparison, simulation table).
- **UC8 Weather Simulation:** choose a historical operating day and a model. The recorded daily averages of temperature, humidity, rainfall, wind and cloud cover are shown; change them and click **Run Simulation**. Every hour is shifted by the same amount (daily pattern kept). Output: original and modified daily totals, difference in rentals and %, and a comparison chart.
- **Load CSV:** File → Open Seoul Bike CSV… (`Ctrl+O`). The source file is never edited. Malformed files produce visible errors.

## Requirements

Python 3.10+ and Windows/macOS/Linux with a desktop GUI. Recommended Python 3.11.

```bash
cd Final/desktop_app
python -m pip install -r requirements.txt
python app.py
```

When run in the full repository checkout, the program automatically finds `SeoulBikeData.csv` in the repository root. Alternatively:

```bash
python app.py --data ../../SeoulBikeData.csv
```

Or use **File → Open Seoul Bike CSV…** and select your CSV manually.

## Dataset interpretation

The Seoul Bike historical dataset spans **2017-12-01 to 2018-11-30** (hourly). This is one available 12-month observation range, **not the 2018 calendar year**. Calendar-year options for 2017 and 2018 are partial; the UI explicitly shows observed-hour counts. A missing hour/day/month is never silently treated as a measured zero. `Rented Bike Count` is citywide hourly demand, **not station availability**.

The app accepts the original source CSV format: `Date` (dd/mm/yyyy), `Hour` (0–23), `Rented Bike Count`. It parses `latin1`-compatible input, validates missing/invalid/duplicate timestamps and rental counts, and uses `Timestamp = Date + Hour` without modifying the source.

## UC6 evaluation methodology

- The app follows `Week-7/week7_seoul_ai_hybrid.ipynb`, the CSV-only Week 7 notebook. All training targets precede **15 October 2018**. Evaluation uses the fixed **15–28 October 2018** holdout, in Seoul local time. Each scored target hour and both preceding hours must have consecutive operating observations. MAE and RMSE use the same available hours for all models. The chart leaves gaps where a common comparison is unavailable.
- **Week 5 Calibrated** uses the Week 5 least-squares equation with the intercept, previous-hour rentals, target-hour temperature and humidity, and 23 hour indicators (midnight is the reference). Its coefficients use the full Week 7 training window, as in the notebook's standalone benchmark.
- **B1 Direct AI** uses target-hour weather and calendar features. **B3 Hybrid AI** also uses two rental lags. Both use the notebook's forest settings of 300 trees, a minimum leaf size of 3, and random seed 42. The B3 least-squares baseline fits the first 70% of training hours. The residual forest fits the remaining 30% against that same baseline before clipping. At evaluation, the app displays `max(0, raw baseline)` and `max(0, raw baseline + predicted residual)` as separate lines.
- Historical target-hour weather stands in for a perfect weather forecast. Rental lags come from observations available at each one-hour-ahead prediction time, including earlier hours within the evaluation interval. A 7-day selection therefore reports a series of hourly predictions. UC6 uses the original CSV weather and calendar fields and runs offline.

## Structure

```
Final/desktop_app/
├── app.py                       # Program entry point
├── requirements.txt
├── README.md
├── seoul_bike/
│   ├── __init__.py
│   ├── data.py                   # Dataset loading and validation
│   ├── statistics.py             # Pure UC1–UC4 aggregation functions
│   ├── model_comparison.py       # UC6 training and held-out evaluation (models reused by UC5/UC8)
│   ├── forecast.py               # UC5 Open-Meteo forecast and UC8 weather simulation
│   └── ui.py                     # PySide6 tabs, controls, Matplotlib charts
└── tests/
    ├── test_statistics.py
    ├── test_model_comparison.py
    ├── test_model_comparison_ui.py
    └── test_forecast.py
```

## Run automated tests

```bash
python -m pip install pytest
python -m pytest -q
```

The UC5, UC6 and UC8 tests use the repository CSV (the Open-Meteo API is mocked in the tests). The Qt integration test defaults to the offscreen platform so it can also run without a display.

## Current limitations

- UC6 uses the original Week 7 holdout. An alternate CSV needs rental history before the holdout, data within it, and the original temperature, humidity, rainfall, wind, holiday and operating-day columns.
- UC5 needs Internet access. Future public holidays are unknown and assumed to be normal days.
- The Week 6 cloud model (and the cloud cover input of UC8) needs `open-meteo-37.57N126.96E27m.csv` (historical cloud cover, UTC) next to `SeoulBikeData.csv`; without it the other models still work.
- The UC5/UC8 models are trained in the background after loading the CSV (a few seconds).
- A chart summarizes only observations available in the CSV; it does not fill missing periods with invented values.
- Daily and monthly total rental counts are raw totals; the mean rentals/hour is provided separately for fairer comparison of uneven observation coverage.
