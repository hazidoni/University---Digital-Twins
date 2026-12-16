"""UC5 and UC8 checks: recursive forecast, API errors and weather simulation."""
from unittest.mock import patch

import pandas as pd
import pytest
import requests

from seoul_bike.data import find_default_dataset, load_bike_data
from seoul_bike.forecast import (
    CLOUD_FILE, FORECAST_MODELS, ForecastError, add_cloud_cover, available_models,
    change_weather, day_weather, fetch_weather_forecast, future_forecast, load_cloud_cover,
    recursive_forecast, run_simulation, simulation_days, train_forecast_models,
)
from seoul_bike.model_comparison import WEEK5


@pytest.fixture(scope="module")
def dataset():
    path = find_default_dataset()
    if path is None:
        pytest.skip("Repository SeoulBikeData.csv is required for these checks.")
    data = load_bike_data(path)
    cloud_path = find_default_dataset(filename=CLOUD_FILE)
    if cloud_path is not None:
        data = add_cloud_cover(data, load_cloud_cover(cloud_path))
    return data


@pytest.fixture(scope="module")
def models(dataset):
    return train_forecast_models(dataset)


def fake_weather(hours=24):
    index = pd.date_range("2030-05-01 00:00", periods=hours, freq="h", name="Timestamp")
    return pd.DataFrame({"T_next": 20.0, "H_next": 50.0, "Rain_next": 0.0,
                         "Wind_next": 2.0, "Cloud_next": 30.0}, index=index)


def test_recursive_forecast_feeds_predictions_forward(models):
    weather = fake_weather(3)
    result = recursive_forecast(models, WEEK5, weather, d_t=500, d_t1=400)
    coef = models["week5"]
    # Hour 2 must use the hour-1 prediction as its lag input.
    first = max(0, coef[0] + coef[1] * 500 + coef[2] * 20 + coef[3] * 50 + 0)
    second = max(0, coef[0] + coef[1] * first + coef[2] * 20 + coef[3] * 50 + coef[4])
    assert result.iloc[0] == pytest.approx(first)
    assert result.iloc[1] == pytest.approx(second)


def test_every_model_gives_non_negative_forecast(models):
    assert available_models(models) == list(FORECAST_MODELS)
    for name in available_models(models):
        table, note = future_forecast(models, name, fake_weather(24))
        assert len(table) == 24
        assert (table["Predicted rentals / hour"] >= 0).all()
        assert (table["Status"] == "unvalidated future estimate").all()
        assert "not live data" in note


def test_api_failure_raises_visible_error():
    with patch("seoul_bike.forecast.requests.get", side_effect=requests.ConnectionError("offline")):
        with pytest.raises(ForecastError, match="unavailable"):
            fetch_weather_forecast(24)


def test_simulation_compares_original_and_modified_weather(dataset, models):
    days = simulation_days(dataset)
    weather, d_t, d_t1 = day_weather(dataset, days[-1])
    assert len(weather) == 24
    changed = change_weather(weather, {"T_next": weather["T_next"].mean() + 5, "H_next": 150})
    assert changed["T_next"].mean() == pytest.approx(weather["T_next"].mean() + 5)
    assert changed["H_next"].max() <= 100

    same = run_simulation(models, WEEK5, weather, {}, d_t, d_t1)
    assert (same["Difference (rentals)"] == 0).all()
    colder = run_simulation(models, WEEK5, weather, {"T_next": weather["T_next"].mean() - 10}, d_t, d_t1)
    # The Week 5 temperature coefficient is positive, so colder weather means fewer rentals.
    assert colder["Modified prediction (rentals)"].sum() < colder["Original prediction (rentals)"].sum()
