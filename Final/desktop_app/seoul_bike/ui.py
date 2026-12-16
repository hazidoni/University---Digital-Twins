"""Dark desktop UI: statistics (UC1-UC4), forecast (UC5), model comparison (UC6),
CSV export (UC7) and weather simulation (UC8)."""
from pathlib import Path

from PySide6.QtCore import QThread, Qt, Signal, Slot
from PySide6.QtGui import QAction, QColor, QPalette
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)
import pandas as pd
from matplotlib import dates as mdates
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from seoul_bike.data import BikeDataError, find_default_dataset, load_bike_data
from seoul_bike.forecast import (
    CLOUD_FILE, HORIZONS, WEATHER_INPUTS, add_cloud_cover, available_models,
    day_weather, fetch_weather_forecast, future_forecast, load_cloud_cover, run_simulation,
    simulation_days, train_forecast_models,
)
from seoul_bike.model_comparison import (
    BASELINE, DURATIONS, HYBRID, MODELS, OBSERVED,
    evaluate_interval, fit_and_predict, prepare_comparison,
)
from seoul_bike.statistics import (
    annual_selections, annual_statistics, monthly_selections, monthly_statistics,
    seasonal_statistics, weekly_selections, weekly_statistics,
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
    min-height: 23px;
    padding: 10px 14px; margin-right: 4px;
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
QPushButton:disabled {{ background: #1d3047; color: {MUTED}; border: 1px solid {BORDER}; }}
QDoubleSpinBox {{
    background: {SURFACE_ALT}; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 7px; padding: 6px 8px;
}}
QTableWidget {{
    background: {SURFACE}; color: {TEXT}; gridline-color: {BORDER};
    border: 1px solid {BORDER}; border-radius: 7px;
}}
QHeaderView::section {{
    background: {SURFACE_ALT}; color: {MUTED}; border: 0; padding: 6px;
}}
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

    def bar_chart(self, labels: list[str], values, title: str, x_label: str,
                  y_label: str = "Number of rentals", highlight: int | None = None):
        ax = self.axes
        ax.clear()
        ax.set_facecolor(SURFACE)

        self._labels = [str(label) for label in labels]
        self._values = [float(value) for value in values]
        self._hover_index = None
        self._selected_index = None
        positions = list(range(len(self._labels)))
        colors = [BAR] * len(positions)
        if highlight is not None:
            colors[highlight] = "#fbbf24"
        # NaN values (days without observations) are simply not drawn: missing, not zero.
        self._bars = list(ax.bar(positions, self._values, color=colors, width=0.72, zorder=3))

        ax.set_xticks(positions, self._labels, rotation=40, ha="right")
        ax.set_ylabel(y_label, color=MUTED, labelpad=8)
        ax.set_xlabel(x_label, color=MUTED, labelpad=10)
        ax.set_title(title, fontsize=14, weight="bold", color=TEXT, pad=15)
        ax.grid(axis="y", color=GRID, alpha=0.75, linewidth=0.8, zorder=0)
        ax.tick_params(axis="both", colors=MUTED, labelsize=9, length=0, pad=7)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        for spine in ax.spines.values():
            spine.set_visible(False)

        # Headroom makes the value bubble readable even over the tallest bar.
        maximum = max((value for value in self._values if value >= 0), default=0)  # skips NaN
        ax.set_ylim(0, max(1, maximum * 1.22))

        # ax.clear() removes earlier annotations: recreate both on the new axes.
        self._hover_note = self._new_note(ACCENT)
        self._selected_note = self._new_note("#fbbf24")
        self.draw_idle()


class SummaryPanel(QFrame):
    def __init__(self, names=("Total rentals", "Average rentals / hour", "Busiest period", "Recorded hours")):
        super().__init__()
        self.setObjectName("SummaryPanel")
        layout = QGridLayout(self)
        layout.setContentsMargins(19, 16, 19, 16)
        layout.setHorizontalSpacing(24)
        layout.setVerticalSpacing(12)
        self.fields: dict[str, QLabel] = {}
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


def fill_table(table: QTableWidget, frame: pd.DataFrame, index_label: str, bold_row: int | None = None):
    """Show a DataFrame (index as first column) in a read-only QTableWidget."""
    table.clear()
    table.setRowCount(len(frame))
    table.setColumnCount(len(frame.columns) + 1)
    table.setHorizontalHeaderLabels([index_label, *frame.columns])
    for row, (key, values) in enumerate(frame.iterrows()):
        cells = [key.strftime("%Y-%m-%d %H:%M") if isinstance(key, pd.Timestamp) else str(key)]
        for value in values:
            if isinstance(value, float):
                cells.append("—" if pd.isna(value) else f"{value:,.1f}")
            elif isinstance(value, int):
                cells.append(f"{value:,}")
            else:
                cells.append(str(value))
        for column, text in enumerate(cells):
            item = QTableWidgetItem(text)
            if row == bold_row:
                item.setForeground(QColor("#61e1b5"))
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            table.setItem(row, column, item)


def make_table() -> QTableWidget:
    table = QTableWidget()
    table.verticalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.setEditTriggers(QTableWidget.NoEditTriggers)
    table.setSelectionMode(QTableWidget.NoSelection)
    return table


def export_csv(parent: QWidget, frame: pd.DataFrame | None, default_name: str):
    """UC7: save the currently displayed result table with a file-save dialog."""
    if frame is None or frame.empty:
        QMessageBox.information(parent, "Export CSV", "There is no result to export yet.")
        return
    filename, _ = QFileDialog.getSaveFileName(
        parent, "Export CSV", str(Path.home() / default_name), "CSV files (*.csv)")
    if not filename:
        return
    try:
        # utf-8-sig so that Excel shows the degree sign correctly
        frame.to_csv(filename, encoding="utf-8-sig")
    except OSError as exc:
        QMessageBox.critical(parent, "Export failed", str(exc))
        return
    QMessageBox.information(parent, "Export CSV", f"Saved {len(frame)} rows to\n{filename}")


def scroll_page(widget: QWidget, title: str, subtitle: str) -> QVBoxLayout:
    """Create the scrollable page used by every tab and return its layout."""
    outer = QVBoxLayout(widget)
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
    title_label = QLabel(title)
    title_label.setObjectName("SectionTitle")
    subtitle_label = QLabel(subtitle)
    subtitle_label.setObjectName("SectionSubtitle")
    subtitle_label.setWordWrap(True)
    layout.addWidget(title_label)
    layout.addWidget(subtitle_label)
    return layout


class StatisticsTab(QWidget):
    """UC1 annual, UC2 monthly, UC3 weekly and UC4 seasonal statistics."""

    TITLES = {
        "annual": ("Annual rental statistics", "Select year or full period:"),
        "monthly": ("Monthly rental statistics", "Select year and month:"),
        "weekly": ("Weekly rental statistics (Monday–Sunday)", "Select ISO week:"),
        "seasonal": ("Seasonal comparison", "Highlight season:"),
    }

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.data = None
        self.table_data = None  # what Export CSV saves

        title, heading_text = self.TITLES[kind]
        layout = scroll_page(self, title, "Explore observed citywide bike rental demand in Seoul.")

        controls = QHBoxLayout()
        controls.setSpacing(12)
        heading = QLabel(heading_text)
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
        self.export_button = QPushButton("Export CSV")
        self.export_button.clicked.connect(
            lambda: export_csv(self, self.table_data, f"seoul_{self.kind}_statistics.csv"))
        controls.addWidget(self.export_button)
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

        # Only the seasonal comparison has a table (UC4 output).
        self.table = make_table()
        self.table.setFixedHeight(170)
        self.table.setVisible(kind == "seasonal")
        layout.addWidget(self.table)

    def set_data(self, data):
        self.data = data
        self.selector.blockSignals(True)
        self.selector.clear()
        if self.kind == "annual":
            for label, key in annual_selections(data):
                self.selector.addItem(label, key)
        elif self.kind == "monthly":
            for month in monthly_selections(data):
                self.selector.addItem(month, month)
        elif self.kind == "weekly":
            for label, key in weekly_selections(data):
                self.selector.addItem(label, key)
        else:
            self.selector.addItem("All seasons (highest demand)", None)
            for season in seasonal_statistics(data).index:
                self.selector.addItem(season, season)
        if self.kind in ("monthly", "weekly") and self.selector.count():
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
            start, end = result.first_timestamp, result.last_timestamp
            self.table_data = result.monthly_totals.rename("Total rentals").to_frame()
            self.table_data.index = self.table_data.index.astype(str).rename("Month")
        elif self.kind == "monthly":
            result = monthly_statistics(self.data, value)
            labels = [x.strftime("%d %b") for x in result.daily_totals.index]
            self.chart.bar_chart(labels, result.daily_totals.to_numpy(),
                                 f"Daily rental totals — {result.month}", "Observed day")
            peak = f"{result.busiest_day} ({result.busiest_day_rentals:,.0f})"
            start, end = result.first_timestamp, result.last_timestamp
            self.table_data = result.daily_totals.rename("Total rentals").to_frame()
            self.table_data.index = self.table_data.index.date
            self.table_data.index.name = "Date"
        elif self.kind == "weekly":
            result = weekly_statistics(self.data, value)
            labels = [x.strftime("%a %d %b") + ("\n(no data)" if pd.isna(v) else "")
                      for x, v in result.daily_totals.items()]
            self.chart.bar_chart(labels, result.daily_totals.to_numpy(),
                                 f"Daily rental totals — week of {result.week_start:%Y-%m-%d}", "Day")
            peak = f"{result.busiest_day} ({result.busiest_day_rentals:,.0f})"
            start, end = result.week_start, result.week_end
            self.table_data = result.daily_totals.rename("Total rentals").to_frame()
            self.table_data.index = self.table_data.index.date
            self.table_data.index.name = "Date"
        else:
            self._refresh_seasonal(value)
            return
        self.summary.update_stats(total=result.total_rentals, average=result.mean_hourly_rentals,
                                  peak=peak, hours=result.covered_hours)
        self.description.setText(f"Period: {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M}. "
                                 f"{result.coverage_note}")

    def _refresh_seasonal(self, season):
        table = seasonal_statistics(self.data)
        best = table["Average rentals / hour"].idxmax()
        shown = season or best
        position = list(table.index).index(shown)
        self.chart.bar_chart(list(table.index), table["Average rentals / hour"].to_numpy(),
                             "Average rentals per observed hour by season", "Season",
                             y_label="Rentals per hour", highlight=position)
        row = table.loc[shown]
        self.summary.update_stats(total=row["Total rentals"], average=row["Average rentals / hour"],
                                  peak=f"{best} (highest average)", hours=int(row["Observed hours"]))
        self.description.setText(
            f"Showing {shown}. Seasons are compared by average rentals per observed hour, "
            "because the number of observed hours differs between seasons.")
        fill_table(self.table, table, "Season", bold_row=list(table.index).index(best))
        self.table_data = table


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


class Worker(QThread):
    """Run a slow function (model training, API download) without freezing the window.

    The function gets one argument: a progress callback that takes a status text.
    """
    progress = Signal(str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, function, parent):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            result = self.function(self.progress.emit)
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
        self.result = None

        layout = scroll_page(
            self, "Compare historical rental predictions",
            "Held-out period: 15–28 October 2018. Each hour uses the weather recorded for that hour "
            "(perfect weather forecast assumption). Lagged rentals use observations already available "
            "at prediction time.")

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
        self.export_button = QPushButton("Export CSV")
        self.export_button.clicked.connect(self._export)
        controls.addWidget(self.export_button, 1, 3)
        controls.setColumnStretch(4, 1)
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

    def _export(self):
        frame = None if self.result is None else self.result.hourly
        export_csv(self, frame, "seoul_model_comparison_hourly.csv")

    def _reset_results(self):
        self.result = None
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
        data = self.data
        # fit_and_predict is looked up when the worker runs (the tests replace it).
        self.worker = Worker(lambda progress: fit_and_predict(data, progress), self)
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
        self.result = result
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


class LineChart(FigureCanvasQTAgg):
    """Simple hourly line chart used by the forecast (UC5) and the simulation (UC8)."""

    COLORS = (ACCENT, "#fbbf24", "#61e1b5")

    def __init__(self):
        super().__init__(Figure(facecolor=SURFACE, layout="constrained"))
        self.setMinimumHeight(335)
        self.axes = self.figure.add_subplot(111)
        self.plot(None)

    def plot(self, frame: pd.DataFrame | None, columns=(), title=""):
        ax = self.axes
        ax.clear()
        ax.set_facecolor(SURFACE)
        ax.tick_params(colors=MUTED, labelsize=9)
        for spine in ax.spines.values():
            spine.set_color(BORDER)
        ax.grid(color=GRID, alpha=0.7)
        if frame is None:
            ax.set_xticks([])
            ax.set_yticks([])
            self.draw_idle()
            return
        for column, color in zip(columns, self.COLORS):
            ax.plot(frame.index, frame[column], label=column, color=color, linewidth=2)
        ax.set_title(title, color=TEXT, fontsize=13, weight="bold")
        ax.set_ylabel("Rentals per hour", color=MUTED)
        ax.set_xlabel("Seoul local time", color=MUTED)
        ax.set_ylim(bottom=0)
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.xaxis.set_major_locator(mdates.HourLocator(interval=max(1, len(frame) // 12)))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))
        ax.legend(facecolor=SURFACE_ALT, edgecolor=BORDER, labelcolor=TEXT, fontsize=9)
        self.draw_idle()


class ForecastTab(QWidget):
    """UC5: forecast future hourly demand from Open-Meteo forecast weather."""

    def __init__(self):
        super().__init__()
        self.models = None
        self.worker = None
        self.table_data = None

        layout = scroll_page(
            self, "Future hourly rental forecast",
            "Weather: Open-Meteo Forecast API (Asia/Seoul). Models are trained on the loaded CSV. "
            "Each hour uses the previous hour's PREDICTION as its lagged rental input; no observed "
            "future rentals exist. Public holidays are not known for future hours (assumed none).")

        controls = QHBoxLayout()
        self.horizon = QComboBox()
        for hours in HORIZONS:
            self.horizon.addItem(f"{hours} hours", hours)
        self.model = QComboBox()
        self.model.setMinimumWidth(220)
        self.generate = QPushButton("Generate Forecast")
        self.generate.clicked.connect(self._generate)
        self.export_button = QPushButton("Export CSV")
        self.export_button.clicked.connect(
            lambda: export_csv(self, self.table_data, "seoul_future_forecast.csv"))
        for widget in (QLabel("Horizon"), self.horizon, QLabel("Model"), self.model, self.generate):
            controls.addWidget(widget)
        controls.addStretch()
        controls.addWidget(self.export_button)
        layout.addLayout(controls)

        self.status = QLabel("Load SeoulBikeData.csv first.")
        self.status.setWordWrap(True)
        self.status.setObjectName("CoverageDescription")
        layout.addWidget(self.status)
        self.chart = LineChart()
        layout.addWidget(self.chart, 1)
        self.table = make_table()
        self.table.setMinimumHeight(300)
        layout.addWidget(self.table)
        self.set_models(None)

    def set_models(self, models, message="Training forecast models…"):
        self.models = models
        self.model.clear()
        if models is not None:
            self.model.addItems(available_models(models))
            self.status.setText("Choose a horizon and a model, then click Generate Forecast.")
        else:
            self.status.setText(message)
        self.generate.setEnabled(models is not None and self.worker is None)

    def _generate(self):
        if self.models is None or self.worker is not None:
            return
        models, name, hours = self.models, self.model.currentText(), self.horizon.currentData()

        def work(progress):
            progress("Downloading the Open-Meteo weather forecast…")
            weather = fetch_weather_forecast(hours)
            progress(f"Running {name}…")
            return future_forecast(models, name, weather)

        self.worker = Worker(work, self)
        self.worker.progress.connect(self.status.setText)
        self.worker.completed.connect(self._show)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._finished)
        self.worker.finished.connect(self.worker.deleteLater)
        self.generate.setEnabled(False)
        self.worker.start()

    @Slot(object)
    def _show(self, result):
        table, seed_note = result
        self.table_data = table
        name = table["Model"].iloc[0]
        self.chart.plot(table, ["Predicted rentals / hour"],
                        f"{name} — UNVALIDATED FUTURE ESTIMATE")
        fill_table(self.table, table.drop(columns=["Model", "Status"]), "Time (KST)")
        total = table["Predicted rentals / hour"].sum()
        peak = table["Predicted rentals / hour"].idxmax()
        self.status.setText(
            f"Unvalidated future estimate, {len(table)} hours from {table.index[0]:%Y-%m-%d %H:%M}. "
            f"Predicted total: {total:,.0f} rentals; busiest hour: {peak:%Y-%m-%d %H:%M}. {seed_note}")

    @Slot(str)
    def _failed(self, message):
        # Show the error; never draw invented values.
        self.table_data = None
        self.chart.plot(None)
        self.table.clear()
        self.table.setRowCount(0)
        self.status.setText(f"Forecast failed: {message}")

    @Slot()
    def _finished(self):
        self.worker = None
        self.generate.setEnabled(self.models is not None)


class SimulationTab(QWidget):
    """UC8: change the weather of a historical day and compare the two predictions."""

    def __init__(self):
        super().__init__()
        self.data = None
        self.models = None
        self.weather = None
        self.seed = (0.0, 0.0)
        self.table_data = None

        layout = scroll_page(
            self, "Weather simulation (what-if)",
            "Start from the recorded weather of a historical day. Change the daily average of a "
            "weather value: every hour is shifted by the same amount, so the daily pattern stays. "
            "Both runs start from the two observed hours before midnight and then use their own "
            "predictions as lagged rentals.")

        controls = QHBoxLayout()
        self.day = QComboBox()
        self.day.currentIndexChanged.connect(self._load_day)
        self.model = QComboBox()
        self.model.setMinimumWidth(220)
        for widget in (QLabel("Day"), self.day, QLabel("Model"), self.model):
            controls.addWidget(widget)
        controls.addStretch()
        layout.addLayout(controls)

        grid = QGridLayout()
        self.inputs = {}
        self.recorded = {}
        for row, (column, (label, low, high)) in enumerate(WEATHER_INPUTS.items()):
            box = QDoubleSpinBox()
            box.setRange(low, high)
            box.setDecimals(1)
            box.setSingleStep(1.0 if column != "Rain_next" else 0.5)
            recorded = QLabel("—")
            recorded.setObjectName("FieldLabel")
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(box, row, 1)
            grid.addWidget(recorded, row, 2)
            self.inputs[column] = box
            self.recorded[column] = recorded
        grid.setColumnStretch(3, 1)
        layout.addLayout(grid)

        buttons = QHBoxLayout()
        self.run_button = QPushButton("Run Simulation")
        self.run_button.clicked.connect(self._run)
        reset = QPushButton("Reset to recorded weather")
        reset.clicked.connect(self._load_day)
        self.export_button = QPushButton("Export CSV")
        self.export_button.clicked.connect(
            lambda: export_csv(self, self.table_data, "seoul_weather_simulation.csv"))
        buttons.addWidget(self.run_button)
        buttons.addWidget(reset)
        buttons.addStretch()
        buttons.addWidget(self.export_button)
        layout.addLayout(buttons)

        self.summary = SummaryPanel(("Original prediction (day)", "Modified prediction (day)",
                                     "Difference", "Difference (%)"))
        layout.addWidget(self.summary)
        self.status = QLabel("Load SeoulBikeData.csv first.")
        self.status.setWordWrap(True)
        self.status.setObjectName("CoverageDescription")
        layout.addWidget(self.status)
        self.chart = LineChart()
        layout.addWidget(self.chart, 1)
        self.set_models(None)

    def set_data(self, data):
        self.data = data
        self.day.blockSignals(True)
        self.day.clear()
        for day in simulation_days(data):
            self.day.addItem(day.isoformat(), day)
        self.day.setCurrentIndex(self.day.count() - 1)
        self.day.blockSignals(False)
        self._load_day()

    def set_models(self, models, message="Training forecast models…"):
        self.models = models
        self.model.clear()
        if models is not None:
            self.model.addItems(available_models(models))
            self.status.setText("Change the weather values and click Run Simulation.")
        else:
            self.status.setText(message)
        self.run_button.setEnabled(models is not None and self.weather is not None)

    def _load_day(self):
        """Show the recorded daily averages of the selected day as default values."""
        if self.data is None or self.day.currentData() is None:
            self.weather = None
            return
        self.weather, d_t, d_t1 = day_weather(self.data, self.day.currentData())
        self.seed = (d_t, d_t1)
        for column, box in self.inputs.items():
            average = self.weather[column].mean()
            has_value = not pd.isna(average)  # cloud cover needs the Open-Meteo CSV
            box.setEnabled(has_value)
            box.setValue(average if has_value else 0.0)
            self.recorded[column].setText(f"recorded average: {average:.1f}" if has_value
                                          else "not available (cloud cover CSV not found)")
        self.run_button.setEnabled(self.models is not None)

    def _run(self):
        if self.models is None or self.weather is None:
            return
        name = self.model.currentText()
        new_averages = {column: box.value() for column, box in self.inputs.items() if box.isEnabled()}
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            table = run_simulation(self.models, name, self.weather, new_averages, *self.seed)
        finally:
            QApplication.restoreOverrideCursor()
        original = table["Original prediction (rentals)"].sum()
        modified = table["Modified prediction (rentals)"].sum()
        difference = modified - original
        percent = 100 * difference / original if original > 0 else float("nan")
        self.summary.fields["Original prediction (day)"].setText(f"{original:,.0f}")
        self.summary.fields["Modified prediction (day)"].setText(f"{modified:,.0f}")
        self.summary.fields["Difference"].setText(f"{difference:+,.0f} rentals")
        self.summary.fields["Difference (%)"].setText(f"{percent:+.1f} %")
        self.chart.plot(table, ["Original prediction (rentals)", "Modified prediction (rentals)"],
                        f"{name} — {self.day.currentText()}: recorded vs modified weather")
        self.status.setText("Simulated estimate for planning; it is not an observation.")
        self.table_data = table


class MainWindow(QMainWindow):
    def __init__(self, data_path: str | Path | None = None):
        super().__init__()
        self.setWindowTitle("Seoul Bike Digital Twin")
        self.resize(1240, 810)
        self.setMinimumSize(820, 590)
        self.model_worker = None  # trains the UC5/UC8 forecast models in the background

        self.tabs = QTabWidget()
        self.tabs.setObjectName("AppRoot")
        self.tabs.setDocumentMode(False)
        self.annual_tab = StatisticsTab("annual")
        self.monthly_tab = StatisticsTab("monthly")
        self.weekly_tab = StatisticsTab("weekly")
        self.seasonal_tab = StatisticsTab("seasonal")
        self.forecast_tab = ForecastTab()
        self.comparison_tab = ModelComparisonTab()
        self.simulation_tab = SimulationTab()
        self.statistics_tabs = (self.annual_tab, self.monthly_tab, self.weekly_tab, self.seasonal_tab)
        self.tabs.addTab(self.annual_tab, "UC1 · Annual")
        self.tabs.addTab(self.monthly_tab, "UC2 · Monthly")
        self.tabs.addTab(self.weekly_tab, "UC3 · Weekly")
        self.tabs.addTab(self.seasonal_tab, "UC4 · Seasonal")
        self.tabs.addTab(self.forecast_tab, "UC5 · Future Forecast")
        self.tabs.addTab(self.comparison_tab, "UC6 · Model Comparison")
        self.tabs.addTab(self.simulation_tab, "UC8 · Weather Simulation")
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

    def is_busy(self) -> bool:
        workers = (self.comparison_tab.worker, self.forecast_tab.worker, self.model_worker)
        return any(worker is not None for worker in workers)

    def open_file(self):
        filename, _ = QFileDialog.getOpenFileName(
            self, "Select Seoul Bike dataset", str(Path.home()), "CSV files (*.csv)"
        )
        if filename:
            self.load_file(Path(filename))

    def load_file(self, path: Path):
        if self.is_busy():
            self.statusBar().showMessage("Please wait until the running task finishes.")
            return
        try:
            data = load_bike_data(path)
            for tab in self.statistics_tabs:
                tab.set_data(data)
        except (BikeDataError, ValueError, OSError) as exc:
            QMessageBox.critical(self, "Cannot load dataset", str(exc))
            self.statusBar().showMessage("Dataset load failed; previous data (if any) remain displayed.")
            return
        self.comparison_tab.set_data(data)

        # Week 6 cloud cover (optional): Open-Meteo historical CSV next to the dataset.
        cloud_path = find_default_dataset(path.resolve().parent, CLOUD_FILE)
        if cloud_path is not None:
            try:
                data = add_cloud_cover(data, load_cloud_cover(cloud_path))
            except (ValueError, OSError):
                pass  # the cloud model is simply not offered
        self.statusBar().showMessage(f"Loaded: {path.resolve()}  |  {len(data):,} recorded hours")
        self.start_model_training(data)

    def start_model_training(self, data):
        """Train the UC5/UC8 models on all rows; the tabs are enabled when it finishes."""
        self.forecast_tab.set_models(None)
        self.simulation_tab.set_models(None)
        try:
            self.simulation_tab.set_data(data)
        except (KeyError, ValueError) as exc:
            self.simulation_tab.set_models(None, f"Simulation unavailable: {exc}")
            return
        self.model_worker = Worker(lambda progress: train_forecast_models(data, progress), self)
        self.model_worker.completed.connect(self._models_ready)
        self.model_worker.failed.connect(self._models_failed)
        self.model_worker.finished.connect(self._models_finished)
        self.model_worker.finished.connect(self.model_worker.deleteLater)
        self.model_worker.start()

    @Slot(object)
    def _models_ready(self, models):
        self.forecast_tab.set_models(models)
        self.simulation_tab.set_models(models)

    @Slot(str)
    def _models_failed(self, message):
        self.forecast_tab.set_models(None, f"Forecast models unavailable: {message}")
        self.simulation_tab.set_models(None, f"Forecast models unavailable: {message}")

    @Slot()
    def _models_finished(self):
        self.model_worker = None

    def closeEvent(self, event):
        if self.is_busy():
            self.statusBar().showMessage("A task is still running. You can close the app when it finishes.")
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
