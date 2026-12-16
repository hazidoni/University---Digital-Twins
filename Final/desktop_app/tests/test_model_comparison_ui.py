"""Exercise the UC6 tab and its background worker with a Qt event loop."""
from time import monotonic, sleep

import pytest
from matplotlib.backend_bases import MouseEvent
from PySide6.QtWidgets import QApplication

from seoul_bike import ui
from seoul_bike.data import find_default_dataset
from seoul_bike.model_comparison import BASELINE, HYBRID, MODELS, OBSERVED


def wait_for_worker(tab):
    deadline = monotonic() + 45
    while tab.worker is not None and monotonic() < deadline:
        QApplication.processEvents()
        sleep(0.02)
    assert tab.worker is None, "Model comparison worker did not finish."


def test_model_comparison_failure_retry_hover_and_date_changes(monkeypatch):
    path = find_default_dataset()
    if path is None:
        pytest.skip("Repository SeoulBikeData.csv is required for this check.")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    ui.apply_dark_palette(app)
    window = ui.MainWindow(path)
    window.resize(window.minimumSize())
    window.show()
    tab = window.comparison_tab
    window.tabs.setCurrentWidget(tab)
    app.processEvents()

    def fail(_data, _progress):
        raise RuntimeError("Simulated training failure")

    try:
        assert window.tabs.tabText(window.tabs.indexOf(tab)) == "UC6 · Model Comparison"
        totals = [
            stats.summary.fields["Total rentals"].text()
            for stats in (window.annual_tab, window.monthly_tab)
        ]
        with monkeypatch.context() as patch:
            patch.setattr(ui, "fit_and_predict", fail)
            tab.compare.click()
            assert not tab.compare.isEnabled()
            wait_for_worker(tab)
        assert "Simulated training failure" in tab.status.text()
        assert tab.compare.isEnabled()
        assert tab.predictions is None

        tab.compare.click()
        wait_for_worker(tab)
        assert tab.table.isVisible()
        assert tab.table.rowCount() == len(MODELS)
        assert tab.table.item(2, 0).text() == BASELINE
        assert tab.table.item(3, 0).text() == HYBRID
        assert "Lowest MAE" in tab.summary.text()
        assert "Lowest RMSE" in tab.summary.text()
        assert "Hybrid vs. its baseline" in tab.summary.text()

        chart = tab.chart
        first_hour = chart.hourly.index[0]
        assert chart.axes.get_ylim()[1] > chart.hourly[OBSERVED].max()
        assert [line.get_label() for line in chart.axes.lines[:5]] == [OBSERVED, *MODELS]
        assert "15 Oct\n04:00" in [label.get_text() for label in chart.axes.get_xticklabels()]
        chart.draw()
        x, y = chart.axes.transData.transform((chart.hours[1], chart.hourly[OBSERVED].iloc[1]))
        event = MouseEvent("motion_notify_event", chart, x, y)
        chart.callbacks.process(event.name, event)
        assert chart.note.get_visible()
        assert "2018-10-15 01:00 KST" in chart.note.get_text()
        assert all(name in chart.note.get_text() for name in (OBSERVED, *MODELS))

        cached = tab.predictions
        first_mae = tab.table.item(0, 1).text()
        tab.start.setCurrentIndex(1)
        assert chart.hourly.index[0] != first_hour
        assert tab.table.item(0, 1).text() != first_mae
        tab.duration.setCurrentIndex(2)
        assert len(chart.hourly) == 7 * 24
        assert tab.start.count() == 8
        assert tab.predictions is cached and tab.worker is None
        assert totals == [
            stats.summary.fields["Total rentals"].text()
            for stats in (window.annual_tab, window.monthly_tab)
        ]
    finally:
        for worker in (tab.worker, window.model_worker):
            if worker is not None:
                worker.wait()
        app.processEvents()
        window.close()
