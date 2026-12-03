# Seoul Bike Digital Twin — Desktop App

**Source of requirements:** `Final/application_proposal.md` in `hazidoni/University---Digital-Twins`.

## Implemented

- **UC1 Annual Rental Statistics:** Select full available period or a specific calendar year. Show total rentals, observed-hour mean, busiest month, and bar chart of observed monthly totals. Missing months are not drawn as zero. Displays period boundaries, counts and incomplete calendar-year coverage.
- **UC2 Monthly Rental Statistics:** Select an available `YYYY-MM`. Show monthly total, observed-hour mean, busiest day, and chart of observed daily totals. Missing days are not represented as zero; recorded days/hours are displayed.
- **UC6 Model Comparison:** Choose a start date and a 1-, 3- or 7-day evaluation interval. **Train & Compare Models** fits the models in a background worker. Hover over the chart for exact Seoul-local hours and rental counts. The table highlights the lowest MAE and RMSE, and the summary shows how the hybrid compares with its own baseline. Date and duration changes reuse the held-out predictions for the loaded file.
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
│   ├── statistics.py             # Pure UC1 and UC2 aggregation functions
│   ├── model_comparison.py       # UC6 training and held-out evaluation
│   └── ui.py                     # PySide6 tabs, controls, Matplotlib charts
└── tests/
    ├── test_statistics.py
    ├── test_model_comparison.py
    └── test_model_comparison_ui.py
```

## Run automated tests

```bash
python -m pip install pytest
python -m pytest -q
```

The UC6 tests use the repository CSV. The Qt integration test defaults to the offscreen platform so it can also run without a display.

## Current limitations

- UC6 uses the original Week 7 holdout. An alternate CSV needs rental history before the holdout, data within it, and the original temperature, humidity, rainfall, wind, holiday and operating-day columns.
- UC3, UC4, UC5, UC7 and UC8 remain future use cases.
- A chart summarizes only observations available in the CSV; it does not fill missing periods with invented values.
- Daily and monthly total rental counts are raw totals; the mean rentals/hour is provided separately for fairer comparison of uneven observation coverage.
