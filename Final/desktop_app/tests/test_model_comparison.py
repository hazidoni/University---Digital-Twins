"""UC6 historical evaluation checks against the repository's Seoul Bike CSV."""
from datetime import date
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor

from seoul_bike.data import find_default_dataset, load_bike_data
from seoul_bike.model_comparison import (
    B1_FEATURES, B3_FEATURES, BASELINE, DIRECT, DURATIONS, HYBRID,
    MODELS, OBSERVED, RF_PARAMS, TEST_END, TEST_START, WEEK5,
    evaluate_interval, fit_and_predict, prepare_comparison, week5_matrix,
)


@pytest.fixture(scope="module")
def dataset():
    path = find_default_dataset()
    if path is None:
        pytest.skip("Repository SeoulBikeData.csv is required for these checks.")
    return load_bike_data(path)


@pytest.fixture(scope="module")
def model_run(dataset):
    data = prepare_comparison(dataset)
    original_fit = RandomForestRegressor.fit
    with patch.object(RandomForestRegressor, "fit", autospec=True, side_effect=original_fit) as forest_fit:
        predictions = fit_and_predict(data)
    return data, predictions, forest_fit.call_args_list


def test_training_uses_chronological_disjoint_slices(model_run):
    data, _, fits = model_run
    train, holdout = data.training, data.holdout
    baseline_train, residual_train = np.split(np.arange(len(train)), [int(len(train) * 0.7)])
    direct, direct_x, direct_y = fits[0].args
    residual, residual_x, _ = fits[1].args
    assert len(fits) == 2
    assert train.index.max() < TEST_START <= holdout.index.min() <= holdout.index.max() < TEST_END
    assert train.index.is_monotonic_increasing and holdout.index.is_monotonic_increasing
    assert direct_x.index.equals(train.index)
    assert direct_y.equals(train[OBSERVED])
    assert residual_x.index.equals(train.iloc[residual_train].index)
    assert train.iloc[baseline_train].index.max() < residual_x.index.min()
    assert not holdout.index.intersection(residual_x.index).size
    assert direct_x.columns.tolist() == B1_FEATURES
    assert residual_x.columns.tolist() == B3_FEATURES
    assert OBSERVED not in direct_x and OBSERVED not in residual_x
    for forest in (direct, residual):
        assert all(forest.get_params()[key] == value for key, value in RF_PARAMS.items())


def test_models_predict_common_hours_and_hybrid_uses_its_own_baseline(model_run, dataset):
    data, predictions, fits = model_run
    train, holdout = data.training, data.holdout
    source = dataset.set_index("Timestamp")["Rentals"]
    assert predictions.index.equals(holdout.index)
    assert predictions.columns.tolist() == [OBSERVED, *MODELS]
    assert np.isfinite(predictions).all().all() and (predictions >= 0).all().all()
    np.testing.assert_array_equal(holdout[OBSERVED], source.loc[holdout.index])
    for column, hours in [("D_t", 1), ("D_t1", 2)]:
        np.testing.assert_array_equal(
            holdout[column], source.loc[holdout.index - pd.Timedelta(hours, unit="h")],
        )

    cut = int(len(train) * 0.7)
    baseline_rows, residual_rows = train.iloc[:cut], train.iloc[cut:]
    baseline, *_ = np.linalg.lstsq(week5_matrix(baseline_rows), baseline_rows[OBSERVED], rcond=None)
    full, *_ = np.linalg.lstsq(week5_matrix(train), train[OBSERVED], rcond=None)
    raw = week5_matrix(holdout) @ baseline
    direct, _, _ = fits[0].args
    residual, _, targets = fits[1].args
    np.testing.assert_allclose(targets, residual_rows[OBSERVED] - week5_matrix(residual_rows) @ baseline)
    np.testing.assert_allclose(predictions[BASELINE], np.maximum(0, raw))
    np.testing.assert_allclose(
        predictions[HYBRID], np.maximum(0, raw + residual.predict(holdout[B3_FEATURES])),
    )
    np.testing.assert_allclose(predictions[WEEK5], np.maximum(0, week5_matrix(holdout) @ full))
    np.testing.assert_allclose(predictions[DIRECT], direct.predict(holdout[B1_FEATURES]))
    assert not np.allclose(predictions[WEEK5], predictions[BASELINE])


@pytest.mark.parametrize("days", DURATIONS)
def test_date_selection_updates_results_and_keeps_intervals_in_holdout(model_run, days):
    data, predictions, _ = model_run
    choices = data.start_dates(days)
    assert choices[0] == date(2018, 10, 15)
    assert choices[-1] == (TEST_END - pd.Timedelta(days, unit="D")).date()
    first, last = (evaluate_interval(predictions, day, days) for day in (choices[0], choices[-1]))
    for day, result in [(choices[0], first), (choices[-1], last)]:
        assert len(result.hourly) == days * 24
        assert result.hourly.index[0] == pd.Timestamp(day)
        assert result.scored_hours == len(result.hourly.dropna())
        assert result.hourly.dropna().equals(predictions.loc[result.hourly.dropna().index])
    assert not first.metrics.equals(last.metrics)


def test_metrics_use_only_common_hours_and_preserve_gaps():
    index = pd.DatetimeIndex(["2018-10-15 00:00", "2018-10-15 02:00"], name="Timestamp")
    predictions = pd.DataFrame({
        OBSERVED: [10, 20], WEEK5: [7, 24], DIRECT: [10, 26],
        BASELINE: [4, 28], HYBRID: [9, 23],
    }, index=index)
    result = evaluate_interval(predictions, TEST_START.date(), 1)
    assert result.scored_hours == 2
    assert result.hourly.iloc[1].isna().all()
    assert result.metrics.loc[BASELINE, "MAE"] == pytest.approx(7)
    assert result.metrics.loc[BASELINE, "RMSE"] == pytest.approx(np.sqrt(50))
    assert result.metrics.loc[HYBRID, "MAE"] == pytest.approx(2)
    assert result.metrics.loc[HYBRID, "RMSE"] == pytest.approx(np.sqrt(5))
    with pytest.raises(ValueError, match="holdout"):
        evaluate_interval(predictions, date(2018, 10, 14), 1)
    with pytest.raises(ValueError, match="holdout"):
        evaluate_interval(predictions, date(2018, 10, 28), 3)


def test_gap_and_closed_hour_cannot_supply_a_lag(dataset):
    gap = TEST_START + pd.Timedelta(4, unit="h")
    closed = TEST_START + pd.Timedelta(10, unit="h")
    modified = dataset.loc[dataset["Timestamp"] != gap].copy()
    modified.loc[modified["Timestamp"] == closed, "Functioning Day"] = "No"
    holdout = prepare_comparison(modified).holdout.index
    for bad in (gap, closed):
        assert not holdout.intersection(pd.date_range(bad, periods=3, freq="h")).size
        assert bad + pd.Timedelta(3, unit="h") in holdout


def test_statistics_only_csv_has_clear_comparison_error(dataset):
    with pytest.raises(ValueError, match="requires these CSV columns"):
        prepare_comparison(dataset[["Timestamp", "Rentals"]])
