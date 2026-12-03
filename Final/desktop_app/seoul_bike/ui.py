"""Dark desktop UI for Seoul Bike statistics and model comparison."""
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal, Slot
from PySide6.QtGui import QAction, QColor, QPalette
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)
from matplotlib import dates as mdates
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from seoul_bike.data import BikeDataError, find_default_dataset, load_bike_data
from seoul_bike.model_comparison import (
    BASELINE, DURATIONS, HYBRID, MODELS, OBSERVED,
    evaluate_interval, fit_and_predict, prepare_comparison,
)
from seoul_bike.statistics import (
    annual_selections, annual_statistics, monthly_selections, monthly_statistics,
)

# Explicit colors: the whole interface remains readable with Windows light OR dark mode.
BG = "#0b1220"
SURFACE = "#111e32"
SURFACE_ALT = "#16273f"
BORDER = "#2a415f"
TEXT = "#edf5ff"
MUTED = "#a9bdd6"
ACCENT = "#65b6ff"
BAR = "#4e9de5"
GRID = "#28405a"

STYLESHEET = f"""
QMainWindow, QWidget#AppRoot, QWidget#StatisticsContent, QScrollArea,
QScrollArea > QWidget > QWidget {{
    background: {BG}; color: {TEXT};
}}
QTabWidget {{ background: {BG}; }}
QTabWidget::pane {{ background: {BG}; border: 0; top: 0px; }}
QTabBar {{ background: {BG}; }}
QTabBar::tab {{
    background: {SURFACE}; color: {MUTED};
    border: 1px solid {BORDER};
    border-bottom: 0;
    border-top-left-radius: 8px; border-top-right-radius: 8px;
    min-width: 175px; min-height: 23px;
    padding: 11px 20px; margin-right: 5px;
}}
QTabBar::tab:selected {{
    background: {SURFACE_ALT}; color: {TEXT};
    border-bottom: 3px solid {ACCENT};
    font-weight: 600;
}}
QTabBar::tab:hover:!selected {{ background: #203650; color: {TEXT}; }}
QLabel {{ background: transparent; color: {TEXT}; }}
QLabel#SectionTitle {{ font-size: 19px; font-weight: 700; color: {TEXT}; }}
QLabel#SectionSubtitle {{ color: {MUTED}; font-size: 12px; }}
QLabel#FieldLabel {{ color: {MUTED}; font-size: 12px; }}
QLabel#MetricCaption {{ color: {MUTED}; font-size: 12px; }}
QLabel#MetricValue {{ color: {TEXT}; font-size: 18px; font-weight: 700; }}
QLabel#CoverageDescription {{ color: {MUTED}; font-size: 11px; }}
QFrame#SummaryPanel {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 11px;
}}
QComboBox {{
    background: {SURFACE_ALT}; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 7px;
    padding: 8px 12px; min-height: 18px;
}}
QComboBox:hover, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QComboBox::drop-down {{ border: 0; width: 28px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_ALT}; color: {TEXT};
    border: 1px solid {BORDER};
    selection-background-color: #2565a0;
    selection-color: white;
}}
QPushButton {{
    background: #245c92; color: white;
    border: 1px solid #3476b5; border-radius: 7px;
    min-height: 20px; padding: 8px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: #3075b4; }}
QPushButton:pressed {{ background: #16466e; }}
QMenuBar, QMenu, QStatusBar {{
    background: {SURFACE}; color: {TEXT};
}}
QMenuBar::item:selected, QMenu::item:selected {{ background: #28527d; }}
QStatusBar {{ border-top: 1px solid {BORDER}; }}
QScrollBar:vertical {{ background: {BG}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #36506c; border-radius: 5px; min-height: 26px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
"""


def apply_dark_palette(app: QApplication):
    """Prevent platform/Windows palette colors from overriding text in native widgets."""
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(BG))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor(SURFACE_ALT))
    palette.setColor(QPalette.AlternateBase, QColor(SURFACE))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor(SURFACE_ALT))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.Highlight, QColor("#2d7ac1"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor(SURFACE))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)


class ChartPanel(FigureCanvasQTAgg):
    """Dark Matplotlib bar chart with hover details and click-to-pin labels."""

    def __init__(self, parent=None):
        self.figure = Figure(figsize=(10, 4.3), dpi=100, facecolor=SURFACE)
        super().__init__(self.figure)
        self.setParent(parent)
        self.setMinimumHeight(335)
        self.axes = self.figure.add_subplot(111)
        self.figure.subplots_adjust(left=0.075, right=0.985, top=0.88, bottom=0.24)
        self.setStyleSheet(f"background: {SURFACE}; border-radius: 10px;")

        self._bars = []
        self._labels = []
        self._values = []
        self._hover_index = None
        self._selected_index = None

        # Reuse the annotations instead of creating a new text element on every motion.
        self._hover_note = self._new_note(ACCENT)
        self._selected_note = self._new_note("#fbbf24")
        self.mpl_connect("motion_notify_event", self._on_hover)
        self.mpl_connect("button_press_event", self._on_click)

    def _new_note(self, color):
        note = self.axes.annotate(
            "", xy=(0, 0), xytext=(0, 13), textcoords="offset points",
            ha="center", va="bottom", fontsize=10, fontweight="bold",
            color=TEXT, zorder=10,
            bbox=dict(boxstyle="round,pad=0.55", fc=SURFACE_ALT, ec=color, lw=1.4),
            arrowprops=dict(arrowstyle="-", color=color, lw=1.2),
            annotation_clip=False,
        )
        note.set_visible(False)
        return note

    def _bar_at(self, event):
        """Find the bar under the pointer. The label is triggered by its full rectangle."""
        if event.inaxes is not self.axes:
            return None
        for index, bar in enumerate(self._bars):
            if bar.contains(event)[0]:
                return index
        return None

    def _set_note(self, note, index):
        bar = self._bars[index]
        label = self._labels[index]
        value = self._values[index]
        note.xy = (bar.get_x() + bar.get_width() / 2, bar.get_height())
        note.set_text(f"{label}\n{value:,.0f} rentals")
        note.set_visible(True)

    def _on_hover(self, event):
        index = self._bar_at(event)
        if index == self._hover_index:
            return
        self._hover_index = index
        # A pinned annotation remains visible when the mouse leaves the bar.
        if index is None or index == self._selected_index:
            self._hover_note.set_visible(False)
        else:
            self._set_note(self._hover_note, index)
        self.draw_idle()

    def _on_click(self, event):
        if event.button != 1:
            return
        index = self._bar_at(event)
        if index is None:
            return
        # Clicking the same bar again removes the pinned value.
        self._selected_index = None if index == self._selected_index else index
        if self._selected_index is None:
            self._selected_note.set_visible(False)
        else:
            self._set_note(self._selected_note, self._selected_index)
        if self._hover_index == self._selected_index:
            self._hover_note.set_visible(False)
        self.draw_idle()

    def bar_chart(self, labels: list[str], values, title: str, x_label: str):
        ax = self.axes
        ax.clear()
        ax.set_facecolor(SURFACE)

        self._labels = [str(label) for label in labels]
        self._values = [float(value) for value in values]
        self._hover_index = None
        self._selected_index = None
        positions = list(range(len(self._labels)))
        self._bars = list(ax.bar(positions, self._values, color=BAR, width=0.72, zorder=3))

        ax.set_xticks(positions, self._labels, rotation=40, ha="right")
        ax.set_ylabel("Number of rentals", color=MUTED, labelpad=8)
        ax.set_xlabel(x_label, color=MUTED, labelpad=10)
        ax.set_title(title, fontsize=14, weight="bold", color=TEXT, pad=15)
        ax.grid(axis="y", color=GRID, alpha=0.75, linewidth=0.8, zorder=0)
        ax.tick_params(axis="both", colors=MUTED, labelsize=9, length=0, pad=7)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        for spine in ax.spines.values():
            spine.set_visible(False)

        # Headroom makes the value bubble readable even over the tallest bar.
        maximum = max((value for value in self._values if value >= 0), default=0)
        ax.set_ylim(0, max(1, maximum * 1.22))

        # ax.clear() removes earlier annotations: recreate both on the new axes.
        self._hover_note = self._new_note(ACCENT)
        self._selected_note = self._new_note("#fbbf24")
        self.draw_idle()


class SummaryPanel(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("SummaryPanel")
        layout = QGridLayout(self)
        layout.setContentsMargins(19, 16, 19, 16)
        layout.setHorizontalSpacing(24)
        layout.setVerticalSpacing(12)
        self.fields: dict[str, QLabel] = {}
        names = ["Total rentals", "Average rentals / hour", "Busiest period", "Recorded hours"]
        for col, key in enumerate(names):
            column = QVBoxLayout()
            column.setSpacing(5)
            caption = QLabel(key)
            caption.setObjectName("MetricCaption")
            number = QLabel("—")
            number.setObjectName("MetricValue")
            number.setTextInteractionFlags(Qt.TextSelectableByMouse)
            number.setWordWrap(True)
            column.addWidget(caption)
            column.addWidget(number)
            layout.addLayout(column, 0, col)
            layout.setColumnStretch(col, 1)
            self.fields[key] = number

    def update_stats(self, *, total, average, peak, hours):
        self.fields["Total rentals"].setText(f"{total:,.0f}")
        self.fields["Average rentals / hour"].setText(f"{average:,.1f}")
        self.fields["Busiest period"].setText(peak)
        self.fields["Recorded hours"].setText(f"{hours:,}")


class StatisticsTab(QWidget):
    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.data = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("StatisticsContent")
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 19, 18, 18)
        layout.setSpacing(13)

        title = QLabel("Annual rental statistics" if kind == "annual" else "Monthly rental statistics")
        title.setObjectName("SectionTitle")
        subtitle = QLabel("Explore observed citywide bike rental demand in Seoul.")
        subtitle.setObjectName("SectionSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        controls = QHBoxLayout()
        controls.setSpacing(12)
        heading = QLabel("Select year or full period:" if kind == "annual" else "Select year and month:")
        heading.setObjectName("FieldLabel")
        self.selector = QComboBox()
        self.selector.setMinimumWidth(215)
        self.selector.currentIndexChanged.connect(self.refresh)
        controls.addWidget(heading)
        controls.addWidget(self.selector)
        controls.addStretch()
        refresh_button = QPushButton("Refresh chart")
        refresh_button.clicked.connect(self.refresh)
        controls.addWidget(refresh_button)
        layout.addLayout(controls)

        self.summary = SummaryPanel()
        layout.addWidget(self.summary)
        self.description = QLabel("Load SeoulBikeData.csv to see statistics.")
        self.description.setWordWrap(True)
        self.description.setObjectName("CoverageDescription")
        layout.addWidget(self.description)

        self.chart = ChartPanel(self)
        layout.addWidget(self.chart, stretch=1)
        layout.setStretchFactor(self.chart, 1)

    def set_data(self, data):
        self.data = data
        self.selector.blockSignals(True)
        self.selector.clear()
        if self.kind == "annual":
            for label, key in annual_selections(data):
                self.selector.addItem(label, key)
        else:
            for month in monthly_selections(data):
                self.selector.addItem(month, month)
            if self.selector.count():
                self.selector.setCurrentIndex(self.selector.count() - 1)
        self.selector.blockSignals(False)
        self.refresh()

    def refresh(self, *args):
        if self.data is None or self.selector.currentIndex() < 0:
            return
        value = self.selector.currentData()
        if self.kind == "annual":
            result = annual_statistics(self.data, value)
            labels = [str(x) for x in result.monthly_totals.index]
            self.chart.bar_chart(labels, result.monthly_totals.to_numpy(),
                                 "Monthly rental totals for selected period", "Observed month")
            peak = f"{result.busiest_month} ({result.busiest_month_rentals:,.0f})"
            coverage = (f"Observed: {result.first_timestamp:%Y-%m-%d %H:%M} to "
                        f"{result.last_timestamp:%Y-%m-%d %H:%M}. {result.coverage_note}")
        else:
            result = monthly_statistics(self.data, value)
            labels = [x.strftime("%d %b") for x in result.daily_totals.index]
            self.chart.bar_chart(labels, result.daily_totals.to_numpy(),
                                 f"Daily rental totals — {result.month}", "Observed day")
            peak = f"{result.busiest_day} ({result.busiest_day_rentals:,.0f})"
            coverage = (f"Observed: {result.first_timestamp:%Y-%m-%d %H:%M} to "
                        f"{result.last_timestamp:%Y-%m-%d %H:%M}. {result.coverage_note}")
        self.summary.update_stats(total=result.total_rentals, average=result.mean_hourly_rentals,
                                  peak=peak, hours=result.covered_hours)
        self.description.setText(coverage)


class ComparisonChart(FigureCanvasQTAgg):
    """Hourly lines and a shared tooltip for overlapping model values."""

    def __init__(self):
        super().__init__(Figure(facecolor=SURFACE, layout="constrained"))
        self.setMinimumHeight(335)
        self.axes = self.figure.add_subplot(111)
        self.hourly = None
        self.hovered = None
        self.mpl_connect("motion_notify_event", self._hover)
        self.mpl_connect("figure_leave_event", self._hover)
        self.plot(None)

    def plot(self, hourly):
        self.hourly = hourly
        self.hovered = None
        ax = self.axes
        ax.clear()
        ax.set_facecolor(SURFACE)
        ax.tick_params(colors=MUTED, labelsize=9)
        for spine in ax.spines.values():
            spine.set_color(BORDER)
        ax.grid(axis="y", color=GRID)
        ax.set_ylabel("Rentals per hour", color=MUTED)
        ax.set_xlabel("Seoul local time", color=MUTED)
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))

        if hourly is not None:
            self.hours = mdates.date2num(hourly.index)
            for name, color, style in zip(
                (OBSERVED, *MODELS),
                (TEXT, ACCENT, "#f7ba64", "#b99bff", "#61e1b5"),
                ("-", "--", "-.", ":", "-"),
            ):
                ax.plot(self.hours, hourly[name], label=name, color=color, linestyle=style,
                        linewidth=2 if name == OBSERVED else 1.5)
            ax.set_ylim(bottom=0)
            step = {24: 4, 72: 12, 168: 24}[len(hourly)]
            ax.set_xticks(self.hours[::step], minor=False)
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
            ax.set_xlim(self.hours[0] - 0.02, self.hours[-1] + 0.02)
            ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3, fontsize=9,
                      facecolor=SURFACE_ALT, edgecolor=BORDER, labelcolor=TEXT)
            self.cursor = ax.axvline(self.hours[0], color=MUTED, alpha=0.6, visible=False)
            self.note = ax.text(
                0.02, 0.98, "", transform=ax.transAxes, va="top", fontsize=9,
                color=TEXT, zorder=10, visible=False,
                bbox=dict(boxstyle="round,pad=0.5", fc=SURFACE_ALT, ec=ACCENT),
            )
        else:
            ax.set_xticks([])
            ax.set_yticks([])
        self.draw_idle()

    def _hover(self, event):
        if self.hourly is None:
            return
        index = None
        if event.inaxes is self.axes and event.xdata is not None:
            index = int(abs(self.hours - event.xdata).argmin())
        if index == self.hovered:
            return
        self.hovered = index
        self.note.set_visible(index is not None)
        self.cursor.set_visible(index is not None)
        if index is not None:
            row = self.hourly.iloc[index]
            timestamp = self.hourly.index[index].strftime("%Y-%m-%d %H:%M KST")
            values = (
                [f"{OBSERVED}  {row[OBSERVED]:,.0f} rentals"]
                + [f"{name}  {row[name]:,.2f} rentals" for name in MODELS]
                if row.notna().all() else ["No comparable rentals for this hour"]
            )
            left = index >= len(self.hourly) / 2
            self.note.set_x(0.02 if left else 0.98)
            self.note.set_ha("left" if left else "right")
            self.note.set_text("\n".join([timestamp, *values]))
            self.cursor.set_xdata([self.hours[index]] * 2)
        self.draw_idle()


class ComparisonWorker(QThread):
    progress = Signal(str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, data, parent):
        super().__init__(parent)
        self.data = data

    def run(self):
        try:
            result = fit_and_predict(self.data, self.progress.emit)
        except Exception as exc:
            self.failed.emit(str(exc) or type(exc).__name__)
        else:
            self.completed.emit(result)


class ModelComparisonTab(QWidget):
    busy_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.data = None
        self.predictions = None
        self.worker = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)
        content = QWidget()
        content.setObjectName("StatisticsContent")
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 19, 18, 18)
        layout.setSpacing(13)

        title = QLabel("Compare historical rental predictions")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        subtitle = QLabel(
            "Held-out period: 15–28 October 2018. Each hour uses the weather recorded for that hour "
            "(perfect weather forecast assumption). Lagged rentals use observations already available "
            "at prediction time."
        )
        subtitle.setObjectName("SectionSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        controls = QGridLayout()
        self.start = QComboBox()
        self.start.setAccessibleName("Historical start date")
        self.duration = QComboBox()
        self.duration.setAccessibleName("Duration")
        for days in DURATIONS:
            self.duration.addItem(f"{days} {'day' if days == 1 else 'days'}", days)
        self.compare = QPushButton("Train & Compare Models")
        controls.addWidget(QLabel("Historical start date"), 0, 0)
        controls.addWidget(QLabel("Duration"), 0, 1)
        controls.addWidget(self.start, 1, 0)
        controls.addWidget(self.duration, 1, 1)
        controls.addWidget(self.compare, 1, 2)
        controls.setColumnStretch(3, 1)
        layout.addLayout(controls)

        self.status = QLabel("Load SeoulBikeData.csv to compare models.")
        self.status.setWordWrap(True)
        self.status.setObjectName("CoverageDescription")
        layout.addWidget(self.status)
        self.chart = ComparisonChart()
        layout.addWidget(self.chart, 1)

        self.table = QTableWidget(len(MODELS), 3)
        self.table.setHorizontalHeaderLabels(["Model", "MAE (rentals)", "RMSE (rentals)"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setFixedHeight(
            self.table.horizontalHeader().sizeHint().height()
            + len(MODELS) * self.table.verticalHeader().defaultSectionSize() + 4
        )
        layout.addWidget(self.table)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)

        self.duration.currentIndexChanged.connect(self._update_dates)
        self.start.currentIndexChanged.connect(self._selection_changed)
        self.compare.clicked.connect(self._compare)
        self._reset_results()
        self._update_dates()

    def set_data(self, data):
        self.data = self.predictions = None
        self._reset_results()
        try:
            self.data = prepare_comparison(data)
        except ValueError as exc:
            self._update_dates()
            self.status.setText(str(exc))
        else:
            self._update_dates()

    def _reset_results(self):
        self.chart.plot(None)
        self.table.clearContents()
        self.table.hide()
        self.summary.clear()
        self.summary.hide()

    def _update_dates(self):
        previous = self.start.currentData()
        self.start.blockSignals(True)
        self.start.clear()
        if self.data is not None:
            for day in self.data.start_dates(self.duration.currentData()):
                self.start.addItem(day.isoformat(), day)
            index = self.start.findData(previous)
            if index >= 0:
                self.start.setCurrentIndex(index)
        self.start.blockSignals(False)
        self._update_controls()
        self._selection_changed()

    def _update_controls(self):
        idle = self.worker is None
        can_compare = idle and self.start.count() > 0
        self.start.setEnabled(can_compare)
        self.compare.setEnabled(can_compare)
        self.duration.setEnabled(idle and self.data is not None)

    def _selection_changed(self):
        if self.start.currentData() is None:
            self._reset_results()
            if self.data is not None:
                self.status.setText("No comparable start dates for this duration.")
        elif self.predictions is None:
            self.status.setText("Choose an interval and select Train & Compare Models.")
        else:
            self._show_result()

    def _compare(self):
        if self.worker is not None or self.start.currentData() is None:
            return
        if self.predictions is not None:
            self._show_result()
            return
        self.worker = ComparisonWorker(self.data, self)
        self.worker.progress.connect(self.status.setText)
        self.worker.completed.connect(self._receive_predictions)
        self.worker.failed.connect(self._training_failed)
        self.worker.finished.connect(self._training_finished)
        self.worker.finished.connect(self.worker.deleteLater)
        self.status.setText("Starting model training…")
        self._update_controls()
        self.busy_changed.emit(True)
        self.worker.start()

    @Slot(object)
    def _receive_predictions(self, predictions):
        self.predictions = predictions
        self._show_result()

    @Slot(str)
    def _training_failed(self, message):
        self.status.setText(f"Model training failed. {message}")

    @Slot()
    def _training_finished(self):
        self.worker = None
        self._update_controls()
        self.busy_changed.emit(False)

    def _show_result(self):
        result = evaluate_interval(self.predictions, self.start.currentData(), self.duration.currentData())
        self.chart.plot(result.hourly)
        self.status.setText(
            f"Scored {result.scored_hours} of {len(result.hourly)} hours across all models. "
            "Hover over an hour to inspect its values."
        )
        best = result.metrics.min()
        comparisons = []
        for row, name in enumerate(MODELS):
            self.table.setItem(row, 0, QTableWidgetItem(name))
            for column, metric in enumerate(result.metrics, start=1):
                value = result.metrics.loc[name, metric]
                item = QTableWidgetItem(f"{value:,.2f}")
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if value == best[metric]:
                    item.setForeground(QColor("#61e1b5"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, column, item)
        for metric in result.metrics:
            winners = ", ".join(result.metrics.index[result.metrics[metric].eq(best[metric])])
            delta = result.metrics.loc[HYBRID, metric] - result.metrics.loc[BASELINE, metric]
            if abs(delta) < 0.005:
                change = "unchanged to two decimals"
            else:
                change = f"{abs(delta):,.2f} rentals {'lower' if delta < 0 else 'higher'}"
            comparisons.append(f"Lowest {metric}: {winners}. Hybrid vs. its baseline: {change}.")
        self.summary.setText("\n".join(comparisons))
        self.table.show()
        self.summary.show()


class MainWindow(QMainWindow):
    def __init__(self, data_path: str | Path | None = None):
        super().__init__()
        self.setWindowTitle("Seoul Bike Digital Twin")
        self.resize(1240, 810)
        self.setMinimumSize(820, 590)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("AppRoot")
        self.tabs.setDocumentMode(False)
        self.annual_tab = StatisticsTab("annual")
        self.monthly_tab = StatisticsTab("monthly")
        self.comparison_tab = ModelComparisonTab()
        self.tabs.addTab(self.annual_tab, "UC1 · Annual Statistics")
        self.tabs.addTab(self.monthly_tab, "UC2 · Monthly Statistics")
        self.tabs.addTab(self.comparison_tab, "UC6 · Model Comparison")
        self.setCentralWidget(self.tabs)

        open_action = QAction("Open Seoul Bike CSV…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_file)
        self.comparison_tab.busy_changed.connect(open_action.setDisabled)
        menu = self.menuBar().addMenu("File")
        menu.addAction(open_action)
        self.statusBar().showMessage("Choose File → Open Seoul Bike CSV… to load data")

        path = Path(data_path) if data_path else find_default_dataset()
        if path is not None:
            self.load_file(path)

    def open_file(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select Seoul Bike dataset", str(Path.home()), "CSV files (*.csv)"
        )
        if filename:
            self.load_file(Path(filename))

    def load_file(self, path: Path):
        if self.comparison_tab.worker is not None:
            return
        try:
            data = load_bike_data(path)
            self.annual_tab.set_data(data)
            self.monthly_tab.set_data(data)
        except (BikeDataError, ValueError, OSError) as exc:
            QMessageBox.critical(self, "Cannot load dataset", str(exc))
            self.statusBar().showMessage("Dataset load failed; previous data (if any) remain displayed.")
            return
        self.comparison_tab.set_data(data)
        self.statusBar().showMessage(f"Loaded: {path.resolve()}  |  {len(data):,} recorded hours")

    def closeEvent(self, event):
        if self.comparison_tab.worker is not None:
            self.statusBar().showMessage("Models are training. You can close the app when training finishes.")
            event.ignore()
            return
        super().closeEvent(event)


def run(data_path: str | Path | None = None) -> int:
    import sys
    app = QApplication.instance() or QApplication(sys.argv)
    apply_dark_palette(app)
    window = MainWindow(data_path)
    window.show()
    return app.exec()
