"""Reproduce the CSV-only Week 7 historical benchmark using the Week 5 equation."""
from dataclasses import dataclass
from datetime import date
from typing import Callable

import numpy as np
import pandas as pd


TEST_START = pd.Timestamp("2018-10-15")
TEST_END = pd.Timestamp("2018-10-29")  # exclusive
DURATIONS = (1, 3, 7)
OBSERVED = "Observed Rentals"
WEEK5 = "Week 5 Calibrated"
DIRECT = "B1 Direct AI"
BASELINE = "B3 Baseline"
HYBRID = "B3 Hybrid AI"
MODELS = (WEEK5, DIRECT, BASELINE, HYBRID)

WEATHER = {
    "Temperature(°C)": "T_next",
    "Humidity(%)": "H_next",
    "Rainfall(mm)": "Rain_next",
    "Wind speed (m/s)": "Wind_next",
}
CALENDAR = ["Hour", "Weekday", "Is weekend", "Is holiday", "Month"]
B1_FEATURES = CALENDAR + list(WEATHER.values())
B3_FEATURES = ["D_t", "D_t1", *WEATHER.values(), *CALENDAR]
RF_PARAMS = dict(n_estimators=300, min_samples_leaf=3, random_state=42, n_jobs=-1)
BASE_FIT_SHARE = 0.7


@dataclass(frozen=True)
class ComparisonData:
    training: pd.DataFrame
    holdout: pd.DataFrame
    first_recorded: pd.Timestamp
    last_recorded: pd.Timestamp

    def start_dates(self, days: int) -> list[date]:
        """Return full calendar intervals with at least one comparable hour."""
        if days not in DURATIONS:
            raise ValueError("Choose a duration of 1, 3 or 7 days.")
        duration = pd.Timedelta(days, unit="D")
        return [
            start.date()
            for start in pd.date_range(TEST_START, TEST_END - duration, freq="D")
            if self.first_recorded <= start
            and start + duration - pd.Timedelta(1, unit="h") <= self.last_recorded
            and ((self.holdout.index >= start) & (self.holdout.index < start + duration)).any()
        ]


@dataclass(frozen=True)
class ComparisonResult:
    hourly: pd.DataFrame
    metrics: pd.DataFrame
    scored_hours: int


def prepare_comparison(data: pd.DataFrame) -> ComparisonData:
    """Build target-hour rows with two exact, operating rental lags."""
    missing = (set(WEATHER) | {"Holiday", "Functioning Day"}) - set(data)
    if missing:
        raise ValueError(f"Model comparison requires these CSV columns: {', '.join(sorted(missing))}.")

    data = data.set_index("Timestamp").sort_index()
    frames = data[list(WEATHER)].apply(pd.to_numeric, errors="coerce").rename(columns=WEATHER)
    hours = pd.Series(data.index, index=data.index)
    operating = data["Functioning Day"].eq("Yes")
    valid = (
        operating & operating.shift(1, fill_value=False) & operating.shift(2, fill_value=False)
        & hours.diff().eq(pd.Timedelta(1, unit="h"))
        & hours.diff(2).eq(pd.Timedelta(2, unit="h"))
        & np.isfinite(frames).all(axis=1)
        & frames["H_next"].between(0, 100)
        & data["Holiday"].isin(["Holiday", "No Holiday"])
    )
    rentals = data["Rentals"].astype(float).replace([np.inf, -np.inf], np.nan)
    frames[OBSERVED] = rentals
    frames["D_t"] = rentals.shift(1)
    frames["D_t1"] = rentals.shift(2)
    frames["Hour"] = data.index.hour
    frames["Weekday"] = data.index.day_of_week
    frames["Month"] = data.index.month
    frames["Is weekend"] = (frames["Weekday"] >= 5).astype(int)
    frames["Is holiday"] = data["Holiday"].eq("Holiday").astype(int)
    rows = frames.loc[valid].dropna()
    training = rows.loc[rows.index < TEST_START]
    holdout = rows.loc[(rows.index >= TEST_START) & (rows.index < TEST_END)]
    if holdout.empty:
        raise ValueError("The CSV has no comparable hours in the 15–28 October 2018 holdout.")
    if int(len(training) * BASE_FIT_SHARE) < 27:
        raise ValueError("The CSV has too few training hours before 15 October 2018.")
    return ComparisonData(training, holdout, data.index.min(), data.index.max())


def week5_matrix(rows: pd.DataFrame) -> np.ndarray:
    """Intercept, observed previous demand, target weather and hour effects (00:00 reference)."""
    return np.column_stack(
        [np.ones(len(rows)), rows["D_t"], rows["T_next"], rows["H_next"]]
        + [(rows["Hour"] == hour).astype(float) for hour in range(1, 24)]
    )


def fit_and_predict(
    data: ComparisonData, progress: Callable[[str], None] = lambda _: None,
) -> pd.DataFrame:
    """Fit on pre-holdout rows and predict the entire held-out window once."""
    from sklearn.ensemble import RandomForestRegressor

    train, test = data.training, data.holdout
    cut = int(len(train) * BASE_FIT_SHARE)
    baseline_train, residual_train = train.iloc[:cut], train.iloc[cut:]
    test_matrix = week5_matrix(test)

    progress("Calibrating the Week 5 models…")
    week5, *_ = np.linalg.lstsq(week5_matrix(train), train[OBSERVED], rcond=None)
    baseline, *_ = np.linalg.lstsq(
        week5_matrix(baseline_train), baseline_train[OBSERVED], rcond=None,
    )
    residual_targets = residual_train[OBSERVED] - week5_matrix(residual_train) @ baseline
    baseline_raw = test_matrix @ baseline

    progress("Training B1 Direct AI…")
    direct = RandomForestRegressor(**RF_PARAMS).fit(train[B1_FEATURES], train[OBSERVED])
    progress("Training B3 Hybrid AI…")
    residual = RandomForestRegressor(**RF_PARAMS).fit(
        residual_train[B3_FEATURES], residual_targets,
    )
    predictions = pd.DataFrame({
        OBSERVED: test[OBSERVED],
        WEEK5: np.maximum(0, test_matrix @ week5),
        DIRECT: np.maximum(0, direct.predict(test[B1_FEATURES])),
        BASELINE: np.maximum(0, baseline_raw),
        HYBRID: np.maximum(0, baseline_raw + residual.predict(test[B3_FEATURES])),
    })
    if not np.isfinite(predictions).all().all():
        raise ValueError("Model training produced a non-finite rental prediction.")
    return predictions


def evaluate_interval(
    predictions: pd.DataFrame, start_date: date, days: int,
) -> ComparisonResult:
    """Score common hours and insert chart gaps for hours without comparable predictions."""
    start = pd.Timestamp(start_date)
    end = start + pd.Timedelta(days, unit="D")
    if days not in DURATIONS or start != start.normalize() or start < TEST_START or end > TEST_END:
        raise ValueError("Choose a full 1-, 3- or 7-day interval in the holdout window.")
    window = predictions.loc[(predictions.index >= start) & (predictions.index < end)]
    if window.empty:
        raise ValueError("The selected interval has no comparable rental hours.")
    errors = window[list(MODELS)].sub(window[OBSERVED], axis=0)
    metrics = pd.DataFrame({
        "MAE": errors.abs().mean(),
        "RMSE": np.sqrt(errors.pow(2).mean()),
    })
    hourly = window.reindex(pd.date_range(start, periods=days * 24, freq="h", name="Timestamp"))
    return ComparisonResult(hourly, metrics, len(window))
