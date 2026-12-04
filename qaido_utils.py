"""
QAIDO shared helpers.

Used by BOTH app.py and qaoa_test.py so they read the data the same way.
"""

import re
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd


# The sensor columns QAIDO looks at when it decides "how polluted" a reading is
POLLUTANT_COLUMNS = ["pm25", "pm10", "mq5_adc", "mq9_adc"]

POLLUTANT_LABELS = {
    "pollution_score": "Overall pollution score",
    "pm25": "PM2.5 (µg/m³)",
    "pm10": "PM10 (µg/m³)",
    "mq5_adc": "MQ5 gas",
    "mq9_adc": "MQ9 gas",
}

# Your CSV can use short names. QAIDO renames them to these inside the app.
COLUMN_ALIASES = {
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "mq5": "mq5_adc",
    "mq9": "mq9_adc",
    "pm2.5": "pm25",
    "pm2_5": "pm25",
}

# Extra columns the quantum engine can ALSO read. They describe the
# place and weather where a reading was taken. They count half as much
# as the pollutants (weight 0.5), so pollution still matters most.
CONTEXT_COLUMNS = ["temp", "press", "rel_alt", "gps_alt", "latitude", "longitude"]

CONTEXT_LABELS = {
    "temp": "Temperature (°C)",
    "press": "Air pressure (hPa)",
    "rel_alt": "Height above start (m)",
    "gps_alt": "GPS height (m)",
    "latitude": "GPS latitude",
    "longitude": "GPS longitude",
}

FEATURE_WEIGHTS = {col: 1.0 for col in POLLUTANT_COLUMNS}
FEATURE_WEIGHTS.update({col: 0.5 for col in CONTEXT_COLUMNS})

# Default columns the quantum engine reads
DEFAULT_QAOA_FEATURES = POLLUTANT_COLUMNS + ["temp", "press", "rel_alt", "latitude", "longitude"]

# Columns that tell QAIDO how high the reading was taken (first one found is used)
ALTITUDE_COLUMNS = ["rel_alt", "gps_alt", "altitude"]

# US EPA AQI breakpoints for PM2.5 (24-hour, µg/m³), updated in 2024
# (concentration low, concentration high, AQI low, AQI high, level name)
PM25_BREAKPOINTS = [
    (0.0, 9.0, 0, 50, "Good"),
    (9.1, 35.4, 51, 100, "Moderate"),
    (35.5, 55.4, 101, 150, "Unhealthy for Sensitive Groups"),
    (55.5, 125.4, 151, 200, "Unhealthy"),
    (125.5, 225.4, 201, 300, "Very Unhealthy"),
    (225.5, 325.4, 301, 500, "Hazardous"),
]


# ==========================================
# READING THE CSV
# ==========================================

def standard_names(df):
    """Finds columns even if written differently: MQ5, mq-5, MQ5 (V), PM2.5, Lat..."""
    def compact(name):
        return re.sub(r"[^a-z0-9]", "", str(name).lower())

    def has_numbers(col):
        return pd.to_numeric(df[col], errors="coerce").notna().any()

    rules = [
        ("mq5_adc", lambda c: c.startswith("mq5")),
        ("mq9_adc", lambda c: c.startswith("mq9")),
        ("pm25", lambda c: c.startswith("pm25")),
                ("temp", lambda c: c.startswith("temp")),
        ("press", lambda c: c.startswith("press")),
        ("rel_alt", lambda c: c.startswith("relalt")),
        ("gps_alt", lambda c: c.startswith("gpsalt")),
        ("latitude", lambda c: c in ("lat", "latitude", "gpslat")),
        ("longitude", lambda c: c in ("lon", "lng", "long", "longitude", "gpslon", "gpslng")),
    ]

    columns = list(df.columns)
    renames = {}
    for new, matches in rules:
        if new in columns:
            continue
        for col in sorted(columns, key=lambda c: compact(c).endswith("ppm")):
            if col in renames or not matches(compact(col)) or not has_numbers(col):
                continue
            renames[col] = new
            break
    return renames

def read_sensor_csv(source):
    """
    Reads a normal CSV file.
    Also works if the file was saved as a Markdown table
    (lines that look like | a | b | c |).
    `source` can be a file path or an uploaded file.
    """
    if hasattr(source, "getvalue"):
        text = source.getvalue()
        if isinstance(text, bytes):
            text = text.decode("utf-8-sig")
    else:
        text = Path(source).read_text(encoding="utf-8-sig")

    first_line = text.strip().splitlines()[0] if text.strip() else ""

    if first_line.startswith("|"):
        rows = []
        for line in text.strip().splitlines():
            line = line.strip()
            if not line.startswith("|"):
                continue
            cells = [c.strip() for c in line.strip("|").split("|")]
            # Skip the |---|---:| separator line
            if all(set(c) <= set("-: ") for c in cells):
                continue
            rows.append(",".join(cells))
        text = "\n".join(rows)

    df = pd.read_csv(StringIO(text))
    df.columns = [str(c).strip().lower() for c in df.columns]
    df = df.rename(columns=standard_names(df))

    # No timestamp column? Use time_s (seconds since start) instead
    if "timestamp" not in df.columns and "time_s" in df.columns:
        df["timestamp"] = pd.to_numeric(df["time_s"], errors="coerce")

    # Remember the original order of the readings
    if "reading_no" not in df.columns:
        df["reading_no"] = range(1, len(df) + 1)
    return df


def clean_gps(df):
    """
    Keeps only rows with real GPS points.
    Drops: empty points, points where lat OR lon is 0 (no GPS fix yet),
    impossible numbers, and stray points more than 5 km from the others.
    """
    df = df.copy()
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df = df.dropna(subset=["latitude", "longitude"])

    ok = (
        (df["latitude"].abs() > 1e-6) & (df["longitude"].abs() > 1e-6)
        & df["latitude"].between(-90, 90) & df["longitude"].between(-180, 180)
    )
    if "sats" in df.columns:
        sats = pd.to_numeric(df["sats"], errors="coerce")
        ok &= ~(sats == 0)
    df = df[ok]

    if not df.empty:
        # About 0.045 degrees = 5 km
        far = (
            (df["latitude"] - df["latitude"].median()).abs() > 0.045
        ) | (
            (df["longitude"] - df["longitude"].median()).abs() > 0.045
        )
        df = df[~far]
    return df


def map_view(df):
    """Center point and zoom level that fit all the GPS points."""
    center = {"lat": float(df["latitude"].median()), "lon": float(df["longitude"].median())}
    span = max(np.ptp(df["latitude"]), np.ptp(df["longitude"]), 0.0005)
    zoom = float(np.clip(np.log2(360 / span) - 1, 3, 16))
    return center, zoom


def find_altitude_column(df):
    for col in ALTITUDE_COLUMNS:
        if col in df.columns and pd.to_numeric(df[col], errors="coerce").notna().any():
            return col
    return None


# ==========================================
# POLLUTION SCORE + AIR QUALITY LEVEL
# ==========================================

def pm25_to_aqi(value):
    """Turns a PM2.5 reading into the EPA AQI number (0-500)."""
    if pd.isna(value):
        return np.nan
    value = round(float(value), 1)
    for c_low, c_high, i_low, i_high, _ in PM25_BREAKPOINTS:
        if value <= c_high:
            value = max(value, c_low)
            return round(
                (i_high - i_low) / (c_high - c_low) * (value - c_low) + i_low
            )
    return 500


def pm25_level(value):
    """Turns a PM2.5 reading into a word like 'Good' or 'Unhealthy'."""
    if pd.isna(value):
        return "No data"
    value = round(float(value), 1)
    for _, c_high, _, _, name in PM25_BREAKPOINTS:
        if value <= c_high:
            return name
    return "Hazardous"


def add_pollution_columns(df):
    """
    Adds:
      pollution_score  -> 0 (cleanest reading) to 100 (dirtiest reading)
      pm25_aqi         -> EPA AQI number from PM2.5
      pm25_level       -> EPA AQI word (Good, Moderate, ...)
    """
    df = df.copy()

    scaled_parts = []
    for col in POLLUTANT_COLUMNS:
        if col not in df.columns:
            continue
        values = pd.to_numeric(df[col], errors="coerce")
        df[col] = values
        low, high = values.min(), values.max()
        if pd.isna(low) or high == low:
            scaled = pd.Series(0.0, index=df.index)
        else:
            scaled = (values - low) / (high - low)
        scaled_parts.append(scaled.fillna(0))

    if scaled_parts:
        df["pollution_score"] = (
            sum(scaled_parts) / len(scaled_parts) * 100
        ).round(1)
    else:
        df["pollution_score"] = 0.0

    if "pm25" in df.columns:
        df["pm25_aqi"] = df["pm25"].apply(pm25_to_aqi)
        df["pm25_level"] = df["pm25"].apply(pm25_level)

    return df


# ==========================================
# AREAS (WHERE THE READINGS WERE TAKEN)
# ==========================================

def add_area_column(df, cell_meters=100):
    """
    Gives every reading an 'area' name.

    1. If your CSV already has an 'area' column (for example
       "School gate", "Market"), that is used as-is.
    2. Otherwise QAIDO cuts the map into squares of `cell_meters`
       and names them Area 1, Area 2, ... using the GPS columns.
    """
    df = df.copy()

    if "area" in df.columns and df["area"].notna().any():
        df["area"] = df["area"].fillna("Unknown area").astype(str)
        return df

    if not {"latitude", "longitude"}.issubset(df.columns):
        df["area"] = "Unknown area"
        return df

    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    # 0,0 means the GPS had no fix yet
    no_fix = (lat.abs() < 1e-6) & (lon.abs() < 1e-6)
    lat, lon = lat.mask(no_fix), lon.mask(no_fix)

    # About 111,000 meters in one degree of latitude
    step = cell_meters / 111_000
    cell_keys = (
        np.floor(lat / step).astype("Int64").astype(str)
        + "_"
        + np.floor(lon / step).astype("Int64").astype(str)
    )

    # Number the areas in the order they first appear
    names = {}
    for key, has_gps in zip(cell_keys, lat.notna() & lon.notna()):
        if has_gps and key not in names:
            names[key] = f"Area {len(names) + 1}"

    df["area"] = [
        names.get(key, "No GPS") if ok else "No GPS"
        for key, ok in zip(cell_keys, lat.notna() & lon.notna())
    ]
    return df


def area_summary(df):
    """One row per area: average pollutants, number of readings, center point."""
    agg = {"readings": ("area", "size")}
    for col in ["pollution_score"] + POLLUTANT_COLUMNS:
        if col in df.columns:
            agg[col] = (col, "mean")
    for col in ["latitude", "longitude"]:
        if col in df.columns:
            agg[col] = (col, "mean")

    df = df.copy()
    for col in ["latitude", "longitude"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    summary = (
        df.groupby("area")
        .agg(**agg)
        .reset_index()
        .sort_values("pollution_score", ascending=False)
    )
    return summary.round(2)