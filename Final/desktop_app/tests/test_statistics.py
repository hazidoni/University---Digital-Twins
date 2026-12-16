"""UC1 / UC2 acceptance tests with deliberately incomplete sample periods."""
from pathlib import Path

import pandas as pd
import pytest

from seoul_bike.data import BikeDataError, load_bike_data, find_default_dataset
from seoul_bike.statistics import (
    annual_selections, annual_statistics, monthly_selections, monthly_statistics,
    seasonal_statistics, weekly_selections, weekly_statistics,
)


@pytest.fixture
def bike_csv(tmp_path: Path):
    path = tmp_path / "SeoulBikeData.csv"
    pd.DataFrame([
        {"Date": "31/12/2017", "Hour": 23, "Rented Bike Count": 10},
        {"Date": "01/01/2018", "Hour": 0, "Rented Bike Count": 20},
        {"Date": "01/01/2018", "Hour": 1, "Rented Bike Count": 30},
        {"Date": "03/01/2018", "Hour": 12, "Rented Bike Count": 70},
        {"Date": "02/02/2018", "Hour": 8, "Rented Bike Count": 50},
    ]).to_csv(path, index=False, encoding="latin1")
    return path


@pytest.fixture
def data(bike_csv):
    return load_bike_data(bike_csv)


def test_loader_parses_dates_hours_and_sorts(data):
    assert len(data) == 5
    assert data.loc[0, "Timestamp"] == pd.Timestamp("2017-12-31 23:00")
    assert data.loc[1, "Timestamp"] == pd.Timestamp("2018-01-01 00:00")
    assert data.loc[3, "Timestamp"] == pd.Timestamp("2018-01-03 12:00")
    assert float(data["Rentals"].sum()) == 180


def test_uc1_full_available_and_partial_calendar_year(data):
    options = annual_selections(data)
    assert [key for _, key in options] == ["all", "year:2017", "year:2018"]
    all_stats = annual_statistics(data, "all")
    assert all_stats.total_rentals == 180
    assert all_stats.mean_hourly_rentals == 36
    assert all_stats.covered_hours == 5
    assert len(all_stats.monthly_totals) == 3  # December, January, February only
    assert all_stats.busiest_month == "2018-01"
    jan_year = annual_statistics(data, "year:2018")
    assert jan_year.total_rentals == 170
    assert jan_year.covered_hours == 4
    assert "incomplete" in jan_year.coverage_note
    assert len(jan_year.monthly_totals) == 2


def test_uc2_daily_totals_peak_and_missing_days(data):
    assert monthly_selections(data) == ["2017-12", "2018-01", "2018-02"]
    stats = monthly_statistics(data, "2018-01")
    assert stats.total_rentals == 120
    assert stats.mean_hourly_rentals == 40
    assert stats.busiest_day == "2018-01-03"
    assert stats.busiest_day_rentals == 70
    assert stats.covered_hours == 3
    assert stats.observed_days == 2
    assert stats.days_in_month == 31
    assert len(stats.daily_totals) == 2  # Jan 2 missing, not zero!
    assert "3/744" in stats.coverage_note


def test_invalid_missing_fields_and_duplicate_hours(bike_csv, tmp_path):
    invalid = tmp_path / "invalid.csv"
    pd.DataFrame([{"Date": "01/01/2018", "Hour": 25, "Rented Bike Count": 2}]).to_csv(invalid, index=False)
    with pytest.raises(BikeDataError, match="Hour"):
        load_bike_data(invalid)

    pd.DataFrame([{"Date": "01/01/2018", "Hour": 0, "Rented Bike Count": -1}]).to_csv(invalid, index=False)
    with pytest.raises(BikeDataError, match="non-negative"):
        load_bike_data(invalid)

    pd.DataFrame([{"Date": "01/01/2018", "Hour": 0, "Rented Bike Count": 5}] * 2).to_csv(invalid, index=False)
    with pytest.raises(BikeDataError, match="Duplicate"):
        load_bike_data(invalid)

    pd.DataFrame([{"Date": "01/01/2018", "Hour": 0}]).to_csv(invalid, index=False)
    with pytest.raises(BikeDataError, match="Missing required"):
        load_bike_data(invalid)


def test_empty_file_and_no_month(bike_csv, tmp_path, data):
    empty = tmp_path / "empty.csv"
    pd.DataFrame(columns=["Date", "Hour", "Rented Bike Count"]).to_csv(empty, index=False)
    with pytest.raises(BikeDataError, match="no observations"):
        load_bike_data(empty)
    with pytest.raises(ValueError, match="No observations"):
        monthly_statistics(data, "2019-01")


def test_uc3_week_has_seven_days_and_missing_days_are_nan(data):
    # 2018-01-03 is a Wednesday; its week is Mon 2018-01-01 .. Sun 2018-01-07.
    result = weekly_statistics(data, "2018-01-03")
    assert result.week_start == pd.Timestamp("2018-01-01")
    assert len(result.daily_totals) == 7
    assert result.daily_totals.iloc[0] == 50  # 20 + 30 on Monday
    assert pd.isna(result.daily_totals.iloc[1])  # Tuesday has no data: missing, not 0
    assert result.total_rentals == 120
    assert result.busiest_day == "Wed 2018-01-03"
    assert "INCOMPLETE" in result.coverage_note
    assert [key for _, key in weekly_selections(data)] == ["2017-12-25", "2018-01-01", "2018-01-29"]


def test_uc4_seasons_report_total_mean_and_count(data):
    frame = data.copy()
    frame["Seasons"] = ["Winter", "Winter", "Winter", "Spring", "Spring"]
    table = seasonal_statistics(frame)
    assert list(table.index) == ["Winter", "Spring"]
    assert table.loc["Winter", "Total rentals"] == 60
    assert table.loc["Winter", "Average rentals / hour"] == 20
    assert table.loc["Spring", "Observed hours"] == 2
    with pytest.raises(ValueError, match="Seasons"):
        seasonal_statistics(data)
