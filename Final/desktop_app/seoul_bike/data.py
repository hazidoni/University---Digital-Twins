"""Load and validate the original Seoul Bike dataset without modifying source files."""
from pathlib import Path

import pandas as pd


REQUIRED_COLUMNS = {"Date", "Hour", "Rented Bike Count"}


class BikeDataError(ValueError):
    """The selected CSV cannot be used safely for historical statistics."""


def find_default_dataset(app_dir: Path | None = None, filename: str = "SeoulBikeData.csv") -> Path | None:
    """Find a data file (default SeoulBikeData.csv) in the app folder, the repo root or the cwd."""
    root = Path(app_dir or Path(__file__).resolve().parents[1]).resolve()
    candidates = (
        root / filename,
        root.parent / filename,
        root.parent.parent / filename,
        Path.cwd() / filename,
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def load_bike_data(path: str | Path) -> pd.DataFrame:
    """Return a sorted copy with hourly Timestamp and numeric Rentals.

    SeoulBikeData.csv uses latin-1-compatible headers, dates in dd/mm/yyyy format,
    and Hour=0..23. The file remains untouched.
    """
    path = Path(path)
    if not path.is_file():
        raise BikeDataError(f"File does not exist: {path}")
    try:
        frame = pd.read_csv(path, encoding="latin1")
    except (OSError, UnicodeError, pd.errors.ParserError) as exc:
        raise BikeDataError(f"Cannot read Seoul Bike CSV: {exc}") from exc

    frame.columns = frame.columns.str.strip()
    missing = REQUIRED_COLUMNS - set(frame.columns)
    if missing:
        raise BikeDataError(f"Missing required columns: {', '.join(sorted(missing))}")
    if frame.empty:
        raise BikeDataError("The CSV contains no observations.")

    raw_hours = pd.to_numeric(frame["Hour"], errors="coerce")
    if raw_hours.isna().any() or (~raw_hours.between(0, 23)).any() or (raw_hours != raw_hours.astype(int)).any():
        raise BikeDataError("Hour must be a whole number between 0 and 23 for every row.")

    # Explicit parsing: source CSV contains dates like 01/12/2017.
    dates = pd.to_datetime(frame["Date"].astype(str).str.strip(), format="%d/%m/%Y", errors="coerce")
    if dates.isna().any():
        raise BikeDataError("Invalid Date value; expected dd/mm/yyyy (e.g. 01/12/2017).")

    rentals = pd.to_numeric(frame["Rented Bike Count"], errors="coerce")
    if rentals.isna().any() or (rentals < 0).any():
        raise BikeDataError("Rented Bike Count must be non-negative and numeric for every row.")

    frame = frame.copy()
    frame["Timestamp"] = dates + pd.to_timedelta(raw_hours.astype(int), unit="h")
    frame["Rentals"] = rentals
    if frame["Timestamp"].duplicated().any():
        raise BikeDataError("Duplicate hourly timestamps detected; results would be double-counted.")

    return frame.sort_values("Timestamp").reset_index(drop=True)
