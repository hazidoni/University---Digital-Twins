"""UC5 future forecast and UC8 weather what-if simulation.

The models are the same as in UC6 (Week 5 calibrated, B1 Direct AI, B3 Hybrid AI),
plus the Week 6 linear model that also uses cloud cover. For the future we train
them on all available rows. Multistep forecasts are recursive: the prediction for
hour t is used as the lagged rental input for hour t+1 (never observed future rentals).
"""
from datetime import date
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import requests

from seoul_bike.model_comparison import (
    B1_FEATURES, B3_FEATURES, DIRECT, HYBRID, OBSERVED, WEEK5,
    build_model_rows, calendar_features, fit_models, week5_matrix,
)

LATITUDE, LONGITUDE = 37.57, 126.96
TIMEZONE = "Asia/Seoul"
FORECAST_API = "https://api.open-meteo.com/v1/forecast"
CLOUD_FILE = "open-meteo-37.57N126.96E27m.csv"
CLOUD_COLUMN = "Cloud cover (%)"
HORIZONS = (24, 48, 72)

WEEK6_CLOUD = "Week 6 Calibrated + Cloud"
FORECAST_MODELS = (WEEK5, WEEK6_CLOUD, DIRECT, HYBRID)

# Weather inputs of the models: (label in the UI, min, max)
WEATHER_INPUTS = {
    "T_next": ("Temperature (°C)", -30.0, 45.0),
    "H_next": ("Humidity (%)", 0.0, 100.0),
    "Rain_next": ("Rainfall (mm)", 0.0, 50.0),
    "Wind_next": ("Wind speed (m/s)", 0.0, 30.0),
    "Cloud_next": ("Cloud cover (%)", 0.0, 100.0),
}


class ForecastError(RuntimeError):
    """The weather forecast could not be downloaded or is not usable."""


# ---------------------------------------------------------------- cloud cover (Week 6)

def load_cloud_cover(path: str | Path) -> pd.Series:
    """Read the Open-Meteo historical CSV (UTC) and return cloud cover in Seoul local time."""
    raw = pd.read_csv(path, skiprows=3)
    if not {"time", "cloud_cover (%)"}.issubset(raw.columns):
        raise ValueError("Unexpected cloud cover CSV; expected columns time and cloud_cover (%).")
    times = pd.to_datetime(raw["time"], utc=True).dt.tz_convert(TIMEZONE).dt.tz_localize(None)
    cloud = pd.Series(pd.to_numeric(raw["cloud_cover (%)"], errors="coerce").to_numpy(), index=times)
    return cloud[~cloud.index.duplicated()]


def add_cloud_cover(data: pd.DataFrame, cloud: pd.Series) -> pd.DataFrame:
    """Return a copy of the bike data with a cloud cover column joined on the timestamp."""
    data = data.copy()
    data[CLOUD_COLUMN] = data["Timestamp"].map(cloud)
    return data


def cloud_matrix(rows: pd.DataFrame) -> np.ndarray:
    """Week 6 design matrix: Week 5 columns with cloud cover inserted after humidity."""
    week5 = week5_matrix(rows)
    return np.column_stack([week5[:, :4], rows["Cloud_next"], week5[:, 4:]])


# ---------------------------------------------------------------- training

def train_forecast_models(data: pd.DataFrame, progress: Callable[[str], None] = lambda _: None) -> dict:
    """Train every forecast model on all available rows of the loaded CSV."""
    rows = build_model_rows(data)
    models = fit_models(rows, progress)
    # Single-row predictions are much faster without the joblib thread pool.
    models["direct"].set_params(n_jobs=1)
    models["residual"].set_params(n_jobs=1)

    models["cloud"] = None
    if CLOUD_COLUMN in data:
        cloud = data.set_index("Timestamp")[CLOUD_COLUMN].reindex(rows.index)
        cloud_rows = rows.assign(Cloud_next=cloud).dropna(subset=["Cloud_next"])
        if len(cloud_rows) > 100:
            models["cloud"], *_ = np.linalg.lstsq(
                cloud_matrix(cloud_rows), cloud_rows[OBSERVED], rcond=None)

    # Typical rentals per hour of day; used only to start a future forecast.
    operating = data.loc[data["Functioning Day"].eq("Yes")]
    models["hour_profile"] = operating.groupby(operating["Timestamp"].dt.hour)["Rentals"].median()
    return models


def available_models(models: dict) -> list[str]:
    return [name for name in FORECAST_MODELS if name != WEEK6_CLOUD or models["cloud"] is not None]


# ---------------------------------------------------------------- recursive forecast

def predict_one(models: dict, name: str, row: pd.DataFrame) -> float:
    if name == WEEK5:
        value = week5_matrix(row) @ models["week5"]
    elif name == WEEK6_CLOUD:
        value = cloud_matrix(row) @ models["cloud"]
    elif name == DIRECT:
        value = models["direct"].predict(row[B1_FEATURES])
    elif name == HYBRID:
        value = week5_matrix(row) @ models["baseline"] + models["residual"].predict(row[B3_FEATURES])
    else:
        raise ValueError(f"Unknown model: {name}")
    return max(0.0, float(value[0]))


def recursive_forecast(models: dict, name: str, weather: pd.DataFrame,
                       d_t: float, d_t1: float) -> pd.Series:
    """Predict hour by hour; each prediction becomes the lag input of the next hour.

    weather: hourly index with T_next, H_next, Rain_next, Wind_next, Cloud_next
    (optional 'Is holiday' column, default 0). d_t / d_t1: rentals 1 and 2 hours
    before the first weather hour.
    """
    holiday = weather["Is holiday"] if "Is holiday" in weather else np.zeros(len(weather))
    features = weather[list(WEATHER_INPUTS)].join(calendar_features(weather.index, holiday))
    predictions = []
    for timestamp in features.index:
        row = features.loc[[timestamp]].copy()
        row["D_t"] = d_t
        row["D_t1"] = d_t1
        value = predict_one(models, name, row)
        predictions.append(value)
        d_t1, d_t = d_t, value  # feed the PREDICTION forward, not an observation
    return pd.Series(predictions, index=features.index, name=name)


# ---------------------------------------------------------------- UC5: Open-Meteo forecast

def fetch_weather_forecast(hours: int) -> pd.DataFrame:
    """Download the next `hours` hours of forecast weather for Seoul (local time)."""
    params = {
        "latitude": LATITUDE, "longitude": LONGITUDE,
        "hourly": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,cloud_cover",
        "wind_speed_unit": "ms",
        "timezone": TIMEZONE,
        "forecast_days": hours // 24 + 2,
    }
    try:
        response = requests.get(FORECAST_API, params=params, timeout=30)
        response.raise_for_status()
        hourly = response.json()["hourly"]
        weather = pd.DataFrame({
            "T_next": pd.to_numeric(hourly["temperature_2m"], errors="coerce"),
            "H_next": pd.to_numeric(hourly["relative_humidity_2m"], errors="coerce"),
            "Rain_next": pd.to_numeric(hourly["precipitation"], errors="coerce"),
            "Wind_next": pd.to_numeric(hourly["wind_speed_10m"], errors="coerce"),
            "Cloud_next": pd.to_numeric(hourly["cloud_cover"], errors="coerce"),
        }, index=pd.DatetimeIndex(pd.to_datetime(hourly["time"]), name="Timestamp"))
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise ForecastError(f"Open-Meteo forecast is unavailable: {exc}") from exc

    # Only hours after the current Seoul hour, without missing values.
    now = pd.Timestamp.now(tz=TIMEZONE).floor("h").tz_localize(None)
    weather = weather.loc[weather.index > now].dropna().head(hours)
    if len(weather) < hours:
        raise ForecastError(f"Open-Meteo returned only {len(weather)} usable future hours.")
    if not weather.index.to_series().diff().dropna().eq(pd.Timedelta(1, unit="h")).all():
        raise ForecastError("The forecast has missing hours; cannot forecast recursively.")
    return weather


def future_forecast(models: dict, name: str, weather: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Run the selected model on forecast weather. Returns the table and the seed description."""
    first = weather.index[0]
    profile = models["hour_profile"]
    hour_1 = (first - pd.Timedelta(1, unit="h")).hour
    hour_2 = (first - pd.Timedelta(2, unit="h")).hour
    d_t, d_t1 = float(profile[hour_1]), float(profile[hour_2])
    seed_note = (f"Initial lagged rentals (not live data): historical median for {hour_2:02d}:00 "
                 f"= {d_t1:,.0f} and {hour_1:02d}:00 = {d_t:,.0f}.")
    predicted = recursive_forecast(models, name, weather, d_t, d_t1)
    table = pd.DataFrame({
        "Temperature (°C)": weather["T_next"],
        "Humidity (%)": weather["H_next"],
        "Precipitation (mm)": weather["Rain_next"],
        "Wind speed (m/s)": weather["Wind_next"],
        "Cloud cover (%)": weather["Cloud_next"],
        "Predicted rentals / hour": predicted.round(1),
        "Model": name,
        "Status": "unvalidated future estimate",
    })
    return table, seed_note


# ---------------------------------------------------------------- UC8: what-if simulation

def simulation_days(data: pd.DataFrame) -> list[date]:
    """Operating days with all 24 hours and two observed hours before midnight."""
    data = data.set_index("Timestamp")
    days = []
    for day, group in data.groupby(data.index.normalize()):
        previous = [day - pd.Timedelta(h, unit="h") for h in (1, 2)]
        if (len(group) == 24 and group["Functioning Day"].eq("Yes").all()
                and all(p in data.index for p in previous)):
            days.append(day.date())
    return days


def day_weather(data: pd.DataFrame, day: date) -> tuple[pd.DataFrame, float, float]:
    """Recorded weather of a historical day and the observed rentals at 23:00 and 22:00 before it."""
    data = data.set_index("Timestamp")
    start = pd.Timestamp(day)
    hours = data.loc[(data.index >= start) & (data.index < start + pd.Timedelta(1, unit="D"))]
    weather = pd.DataFrame({
        "T_next": hours["Temperature(°C)"].astype(float),
        "H_next": hours["Humidity(%)"].astype(float),
        "Rain_next": hours["Rainfall(mm)"].astype(float),
        "Wind_next": hours["Wind speed (m/s)"].astype(float),
        "Cloud_next": hours[CLOUD_COLUMN].astype(float) if CLOUD_COLUMN in hours else np.nan,
        "Is holiday": hours["Holiday"].eq("Holiday").astype(int),
    })
    d_t = float(data.loc[start - pd.Timedelta(1, unit="h"), "Rentals"])
    d_t1 = float(data.loc[start - pd.Timedelta(2, unit="h"), "Rentals"])
    return weather, d_t, d_t1


def change_weather(weather: pd.DataFrame, new_averages: dict) -> pd.DataFrame:
    """Shift each weather column so its daily average equals the user's value (shape is kept)."""
    changed = weather.copy()
    for column, value in new_averages.items():
        _, low, high = WEATHER_INPUTS[column]
        shift = value - weather[column].mean()
        changed[column] = (weather[column] + shift).clip(low, high)
    return changed


def run_simulation(models: dict, name: str, weather: pd.DataFrame, new_averages: dict,
                   d_t: float, d_t1: float) -> pd.DataFrame:
    """Original vs modified-weather prediction for every hour of the day."""
    original = recursive_forecast(models, name, weather, d_t, d_t1)
    modified = recursive_forecast(models, name, change_weather(weather, new_averages), d_t, d_t1)
    return pd.DataFrame({
        "Original prediction (rentals)": original,
        "Modified prediction (rentals)": modified,
        "Difference (rentals)": modified - original,
        "Model": name,
    })
