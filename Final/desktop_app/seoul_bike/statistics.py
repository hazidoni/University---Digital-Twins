"""Pure, testable UC1 and UC2 statistics; no dependency on PySide6."""
import calendar
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class AnnualStats:
    selection: str
    first_timestamp: pd.Timestamp
    last_timestamp: pd.Timestamp
    covered_hours: int
    total_rentals: float
    mean_hourly_rentals: float
    busiest_month: str
    busiest_month_rentals: float
    monthly_totals: pd.Series
    coverage_note: str


@dataclass(frozen=True)
class MonthlyStats:
    month: str
    first_timestamp: pd.Timestamp
    last_timestamp: pd.Timestamp
    covered_hours: int
    observed_days: int
    days_in_month: int
    total_rentals: float
    mean_hourly_rentals: float
    busiest_day: str
    busiest_day_rentals: float
    daily_totals: pd.Series
    coverage_note: str


def annual_selections(data: pd.DataFrame) -> list[tuple[str, str]]:
    """Include a complete available range, then each calendar year actually observed."""
    first = data["Timestamp"].min()
    last = data["Timestamp"].max()
    items = [(f"All available data ({first:%Y-%m-%d} – {last:%Y-%m-%d})", "all")]
    for year in sorted(data["Timestamp"].dt.year.unique()):
        items.append((str(int(year)), f"year:{int(year)}"))
    return items


def monthly_selections(data: pd.DataFrame) -> list[str]:
    return sorted(data["Timestamp"].dt.strftime("%Y-%m").unique().tolist())


def _get_year(data: pd.DataFrame, selection: str) -> pd.DataFrame:
    if selection == "all":
        return data
    if not selection.startswith("year:"):
        raise ValueError(f"Invalid year selection: {selection}")
    year = int(selection.partition(":")[2])
    return data.loc[data["Timestamp"].dt.year == year]


def annual_statistics(data: pd.DataFrame, selection: str = "all") -> AnnualStats:
    subset = _get_year(data, selection)
    if subset.empty:
        raise ValueError(f"There are no observations for selection {selection!r}.")
    grouped = subset.groupby(subset["Timestamp"].dt.to_period("M"))["Rentals"].sum().sort_index()
    month_key = grouped.idxmax()
    start = subset["Timestamp"].min()
    end = subset["Timestamp"].max()
    expected_span_hours = int((end - start).total_seconds() // 3600) + 1
    # Coverage describes exactly the selected data interval, not an invented calendar year.
    if selection == "all":
        note = f"Available observation range; {len(subset):,}/{expected_span_hours:,} hours present within its boundaries."
    else:
        year = int(selection.partition(":")[2])
        year_hours = (366 if calendar.isleap(year) else 365) * 24
        note = f"Calendar year {year}: {len(subset):,}/{year_hours:,} observed hours; incomplete years are NOT full-year totals."
    return AnnualStats(
        selection=selection,
        first_timestamp=start,
        last_timestamp=end,
        covered_hours=len(subset),
        total_rentals=float(subset["Rentals"].sum()),
        mean_hourly_rentals=float(subset["Rentals"].mean()),
        busiest_month=str(month_key),
        busiest_month_rentals=float(grouped.max()),
        monthly_totals=grouped,
        coverage_note=note,
    )


def monthly_statistics(data: pd.DataFrame, month: str) -> MonthlyStats:
    try:
        period = pd.Period(month, freq="M")
    except ValueError as exc:
        raise ValueError(f"Invalid month {month!r}; expected YYYY-MM") from exc
    subset = data.loc[data["Timestamp"].dt.to_period("M") == period]
    if subset.empty:
        raise ValueError(f"No observations available for {month}.")
    grouped = subset.groupby(subset["Timestamp"].dt.normalize())["Rentals"].sum().sort_index()
    peak_day = grouped.idxmax()
    month_hours = period.days_in_month * 24
    return MonthlyStats(
        month=month,
        first_timestamp=subset["Timestamp"].min(),
        last_timestamp=subset["Timestamp"].max(),
        covered_hours=len(subset),
        observed_days=len(grouped),
        days_in_month=period.days_in_month,
        total_rentals=float(subset["Rentals"].sum()),
        mean_hourly_rentals=float(subset["Rentals"].mean()),
        busiest_day=peak_day.strftime("%Y-%m-%d"),
        busiest_day_rentals=float(grouped.max()),
        daily_totals=grouped,
        coverage_note=(f"{len(grouped)}/{period.days_in_month} observed days; "
                       f"{len(subset):,}/{month_hours:,} recorded hours. Missing days are not represented as zero."),
    )
