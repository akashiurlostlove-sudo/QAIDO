import runpy
from io import StringIO
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

from qaido_utils import (
    CONTEXT_COLUMNS,
    CONTEXT_LABELS,
    DEFAULT_QAOA_FEATURES,
    POLLUTANT_COLUMNS,
    POLLUTANT_LABELS,
    add_area_column,
    add_pollution_columns,
    area_summary,
    clean_gps,
    map_view,
    find_altitude_column,
    read_sensor_csv,
)


# ==========================================
# QAIDO APPLICATION PATHS
# ==========================================
APP_CODE_DIR = Path(__file__).resolve().parent

if getattr(sys, "frozen", False):
    USER_DATA_DIR = Path(sys.executable).resolve().parent / "QAIDO_data"
else:
    USER_DATA_DIR = APP_CODE_DIR

DATA_DIR = USER_DATA_DIR / "data"
ASSETS_DIR = APP_CODE_DIR / "assets"

INPUT_CSV = DATA_DIR / "sensor_data.csv"
OUTPUT_CSV = USER_DATA_DIR / "organized_sensor_data.csv"

QAOA_SCRIPT = APP_CODE_DIR / "qaoa_test.py"

# Put your pictures in the "assets" folder with these names
LOGO_IMAGE = ASSETS_DIR / "logo.png"
BANNER_IMAGE = ASSETS_DIR / "banner.png"

DATA_DIR.mkdir(parents=True, exist_ok=True)

st.set_page_config(
    page_title="QAIDO | Quantum Data Organizer",
    page_icon=str(LOGO_IMAGE) if LOGO_IMAGE.exists() else "⚛️",
    layout="wide",
    initial_sidebar_state="expanded"
)
import base64
BG = Path(__file__).resolve().parent / "assets" / "bg.png"
if BG.exists():
    bg64 = base64.b64encode(BG.read_bytes()).decode()
    img = "u" + "rl('da" + "ta:image/png;base64," + bg64 + "')"
    shade = "linear-gradient(rgba(0,0,0,0.6), rgba(0,0,0,0.6))"
    css = ".stApp {background-image: " + shade + ", " + img + "; background-size: cover; background-attachment: fixed;}"
    tag = "sty" + "le"
    st.markdown("<" + tag + ">" + css + "</" + tag + ">", unsafe_allow_html=True)

GROUP_COLORS = {
    "Higher pollution": "#F43F5E",
    "Lower pollution": "#22D3EE",
    "Same level": "#94A3B8",
}


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def load_sensor_data(path):
    if not path.exists() or path.stat().st_size == 0:
        return None

    try:
        return read_sensor_csv(path)
    except Exception as error:
        st.error(f"Could not read CSV: {error}")
        return None


def load_organized_data():
    """The QAOA results (has the qaido_group column), or None."""
    organized = load_sensor_data(OUTPUT_CSV)
    # Old result files (made by the old engine) are skipped. Run QAOA again.
    if organized is None or not {"qaido_group", "pollution_score"}.issubset(organized.columns):
        return None
    return fix_time(organized)


def fix_time(data):
    """Real dates become dates. Seconds (from time_s) stay as numbers."""
    if "timestamp" in data.columns and not pd.api.types.is_numeric_dtype(data["timestamp"]):
        data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")
    return data


def get_numeric_average(df, column):
    if column not in df.columns:
        return 0

    values = pd.to_numeric(df[column], errors="coerce")
    return values.mean()


def run_qaoa(feature_columns=None):

    if not QAOA_SCRIPT.exists():
        st.error("qaoa_test.py was not found.")
        return

    if not INPUT_CSV.exists() or INPUT_CSV.stat().st_size == 0:
        st.error("Please provide a valid sensor CSV first.")
        return

    stdout_buffer = StringIO()
    stderr_buffer = StringIO()

    try:
        with st.spinner("QAIDO quantum engine is running..."):
            with redirect_stdout(stdout_buffer):
                with redirect_stderr(stderr_buffer):
                    runpy.run_path(
                        str(QAOA_SCRIPT),
                        run_name="__main__",
                        init_globals={"QAOA_FEATURES": feature_columns},
                    )

        st.session_state["qaoa_returncode"] = 0

    except Exception as error:
        stderr_buffer.write("\n" + str(error))
        st.session_state["qaoa_returncode"] = 1

    st.session_state["qaoa_stdout"] = stdout_buffer.getvalue()
    st.session_state["qaoa_stderr"] = stderr_buffer.getvalue()

    if st.session_state["qaoa_returncode"] == 0:
        st.success("QAOA execution completed!")
    else:
        st.error("QAOA execution failed. Check the engine output.")


# ==========================================
# APPLICATION HEADER (WITH IMAGES)
# ==========================================

# Small logo in the top-left corner of the sidebar
if LOGO_IMAGE.exists():
    st.logo(str(LOGO_IMAGE), size="large")

# Big banner picture across the top of the page
if BANNER_IMAGE.exists():
    st.image(str(BANNER_IMAGE), width="stretch")

st.markdown(
    """
    <div style="padding: 8px 0 18px 0;">
        <h1 style="margin-bottom:0;color:#22D3EE;">
            ⚛ QAIDO
        </h1>
        <p style="color:#94A3B8;">
            QUANTUM-ASSISTED INTELLIGENT DATA ORGANIZER
        </p>
    </div>
    """,
    unsafe_allow_html=True
)

# ==========================================
# SIDEBAR
# ==========================================
ASSETS = Path(__file__).resolve().parent / "assets"
st.sidebar.image(
    [str(ASSETS / "pic1.png"), str(ASSETS / "pic2.png")],
    width=80,
)
import json
COUNT_FILE = Path(__file__).resolve().parent / "counts.json"
counts = json.loads(COUNT_FILE.read_text()) if COUNT_FILE.exists() else {"visits": 0, "hearts": 0}

# Count each visitor once
    

# Heart button (one heart per visit)
import json
import gspread

@st.cache_resource
def get_sheet():
    info = json.loads(st.secrets["gcp_json"])
    return gspread.service_account_from_dict(info).open_by_key("1laEiVT66Y8rgmgTfp_L2raDT_zt__AxWf08j8jICz4E").sheet1

sheet = get_sheet()

def read_counts():
    v, h = sheet.get("A2:B2")[0]
    return int(v), int(h)

if "visit_counted" not in st.session_state:
    st.session_state["visit_counted"] = True
    v, h = read_counts()
    sheet.update_acell("A2", v + 1)

if st.sidebar.button("❤️ Heart this app", disabled=st.session_state.get("hearted", False)):
    st.session_state["hearted"] = True
    v, h = read_counts()
    sheet.update_acell("B2", h + 1)

v, h = read_counts()
st.sidebar.write(f"👀 Visits: {v}   ❤️ Hearts: {h}")
st.sidebar.title("QAIDO NAVIGATION")

page = st.sidebar.radio(
    "Select module",
    [
        "Dashboard",
        "QAOA Engine",
        "Pollution Groups",
        "Pollution Map",
        "Health Warnings",
        "Sensor Monitoring",
        "Live Wind",
        "Data Organizer"
    ]
)

st.sidebar.divider()

st.sidebar.caption("SYSTEM INFORMATION")
st.sidebar.write("Engine: Qiskit")
st.sidebar.write("Interface: Streamlit")
st.sidebar.write("Mode: Local simulation")
st.sidebar.write("Made By Max")
st.sidebar.write("RSTF, PROJECT IGMAT")

# ==========================================
# CSV UPLOAD
# ==========================================

st.sidebar.subheader("Sensor Data")

uploaded_file = st.sidebar.file_uploader(
    "Upload sensor CSV",
    type=["csv"]
)

if uploaded_file is not None:
    try:
        uploaded_df = read_sensor_csv(uploaded_file)

        # Short names like mq5, mq9, lat, lon are renamed automatically
        required_columns = ["pm25", "pm10", "mq5_adc", "mq9_adc"]

        missing = [
            col for col in required_columns
            if col not in uploaded_df.columns
        ]

        if missing:
            st.sidebar.error("Missing columns: " + ", ".join(missing))
        else:
            # Save as a clean CSV so every part of QAIDO can read it
            uploaded_df.to_csv(INPUT_CSV, index=False)
            st.sidebar.success("CSV uploaded successfully!")

    except Exception as error:
        st.sidebar.error(f"Upload error: {error}")

# ==========================================
# LOAD DATA
# ==========================================

df = load_sensor_data(INPUT_CSV)

if df is None:
    # Only the Pollution Map can work without a CSV
    if page != "Pollution Map":
        st.warning(
            "No sensor dataset found. Upload a CSV file "
            "or place sensor_data.csv inside the data folder."
        )
        st.stop()
else:
    df = fix_time(df)
    # Adds pollution_score (0-100), pm25_aqi and pm25_level
    df = add_pollution_columns(df)

organized = load_organized_data()

if df is not None:
    with st.expander("Dataset check (click to open)"):
        st.write("Total records:", len(df))
        st.write("Columns:", list(df.columns))
        st.dataframe(df, width="stretch")

# ==========================================
# DASHBOARD
# ==========================================

if page == "Dashboard":

    st.title("Environmental Dashboard")
    st.caption("Overview of QAIDO sensor data and pollution organization.")

    total_records = len(df)
    average_pm25 = get_numeric_average(df, "pm25")
    average_pm10 = get_numeric_average(df, "pm10")

    group_count = organized["qaido_group"].nunique() if organized is not None else 0

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Sensor Records", total_records)
    col2.metric("Average PM2.5", f"{average_pm25:.2f}")
    col3.metric("Average PM10", f"{average_pm10:.2f}")
    col4.metric("QAOA Groups", group_count)

    if organized is None:
        st.info("Open **QAOA Engine** and press RUN to create the pollution groups.")

    # Quick "where is it worst" card
    area_df = add_area_column(df)
    areas = area_summary(area_df)
    if not areas.empty:
        worst = areas.iloc[0]
        st.warning(
            f"📍 Most polluted area right now: **{worst['area']}** "
            f"(score {worst['pollution_score']:.0f} / 100, "
            f"{int(worst['readings'])} readings). See **Pollution Map** for details."
        )

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("PM2.5 Readings")

        if "pm25" in df.columns:
            chart = px.line(df, x="timestamp", y="pm25", markers=True,
                            title="PM2.5 over time")
            st.plotly_chart(chart, width="stretch")

    with right:
        st.subheader("PM10 Readings")

        if "pm10" in df.columns:
            chart = px.line(df, x="timestamp", y="pm10", markers=True,
                            title="PM10 over time")
            st.plotly_chart(chart, width="stretch")

    st.subheader("Recent Sensor Records")
    st.dataframe(df.tail(10), width="stretch")


# ==========================================
# QAOA ENGINE
# ==========================================

elif page == "QAOA Engine":

    st.title("Quantum Optimization Engine")

    st.write(
        "QAOA splits your readings into two groups that are as different "
        "as possible. The group with the higher pollution score is marked "
        "**Higher pollution**."
    )

    st.info(
        "To stay fast on the free plan, QAIDO uses at most 10 qubits. "
        "If you have more than 10 readings, it groups them by area (or by "
        "similar pollution level) first."
    )

    # Choose which CSV columns the quantum engine reads
    all_labels = {**POLLUTANT_LABELS, **CONTEXT_LABELS}
    available = [
        c for c in POLLUTANT_COLUMNS + CONTEXT_COLUMNS
        if c in df.columns and pd.to_numeric(df[c], errors="coerce").notna().any()
    ]
    chosen = st.multiselect(
        "Columns the quantum engine reads",
        options=available,
        default=[c for c in DEFAULT_QAOA_FEATURES if c in available],
        format_func=lambda c: all_labels.get(c, c),
        help="Pollutants count fully. Temperature, pressure, height and GPS "
             "count half, so readings taken in the same place and conditions "
             "are more likely to end up together.",
    )

    if st.button("RUN QAOA OPTIMIZATION", type="primary"):
        if not any(c in POLLUTANT_COLUMNS for c in chosen):
            st.error("Pick at least one pollutant (PM2.5, PM10, MQ5 or MQ9).")
        else:
            run_qaoa(chosen)
        organized = load_organized_data()

    if "qaoa_returncode" in st.session_state:
        if st.session_state["qaoa_returncode"] == 0:
            with st.expander("Quantum engine output", expanded=False):
                st.code(st.session_state.get("qaoa_stdout", ""), language="text")
        else:
            st.error("The QAOA program returned an error.")
            st.code(st.session_state.get("qaoa_stderr", ""), language="text")

    if organized is not None:
        if "qaoa_quality_pct" in organized.columns:
            quality = organized["qaoa_quality_pct"].iloc[0]
            st.metric(
                "Quantum answer quality",
                f"{quality:.0f}%",
                help="Compared with the best split found by checking every "
                     "possible split on a normal computer.",
            )
        st.subheader("Latest Organized Results")
        st.dataframe(organized, width="stretch")
        st.caption("Open **Pollution Groups** to see what the groups mean.")


# ==========================================
# POLLUTION GROUPS (MOST POLLUTED GROUP)
# ==========================================

elif page == "Pollution Groups":

    st.title("Most Polluted Group")

    if organized is None:
        st.info("Run the QAOA engine first. Then come back here.")
        st.stop()

    pollutants = [c for c in POLLUTANT_COLUMNS if c in organized.columns]

    groups = (
        organized.groupby("pollution_category")
        .agg(
            readings=("qaido_group", "size"),
            pollution_score=("pollution_score", "mean"),
            **{c: (c, "mean") for c in pollutants},
        )
        .sort_values("pollution_score", ascending=False)
    )
    if groups.empty:
        st.warning("No groups found yet. Go to QAOA Engine and press RUN again.")
        st.stop()
    worst_name = groups.index[0]
    worst = organized[organized["pollution_category"] == worst_name]
    others = organized[organized["pollution_category"] != worst_name]

    # --- Headline cards ---
    st.subheader(f"🔴 {worst_name}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Readings in it", f"{len(worst)} of {len(organized)}")
    c2.metric("Its pollution score", f"{worst['pollution_score'].mean():.0f} / 100")
    c3.metric("Average PM2.5", f"{worst['pm25'].mean():.1f} µg/m³" if "pm25" in worst.columns else "-")
    if "pm25_level" in worst.columns:
        st.caption(
            "Usual air quality level (US EPA PM2.5 scale): "
            f"**{worst['pm25_level'].mode().iloc[0]}**"
        )

    # --- Which pollutant makes it worse? ---
    if not others.empty and pollutants:
        st.subheader("Which pollutant makes this group worse?")
        rows = []
        for col in pollutants:
            worst_avg = worst[col].mean()
            other_avg = others[col].mean()
            times = worst_avg / other_avg if other_avg else float("nan")
            rows.append({
                "Pollutant": POLLUTANT_LABELS.get(col, col),
                "Most polluted group": round(worst_avg, 2),
                "Other group": round(other_avg, 2),
                "How many times higher": round(times, 2),
            })
        compare = pd.DataFrame(rows).sort_values(
            "How many times higher", ascending=False
        )
        top = compare.iloc[0]
        st.write(
            f"The biggest difference is **{top['Pollutant']}**: it is about "
            f"**{top['How many times higher']}×** higher than in the other group."
        )
        st.dataframe(compare, width="stretch", hide_index=True)

        loelif page == "Pollution Mapng = groups[pollutants].reset_index().melt(
            id_vars="pollution_category", var_name="pollutant", value_name="average"
        )
        long["pollutant"] = long["pollutant"].map(POLLUTANT_LABELS)
        chart = px.bar(
            long, x="pollutant", y="average", color="pollution_category",
            barmode="group", color_discrete_map=GROUP_COLORS,
            title="Average reading per group",
        )
        st.plotly_chart(chart, width="stretch")

    # --- When and where ---
    left, right = st.columns(2)

    with left:
        if "timestamp" in organized.columns:
            st.subheader("When did it happen?")
            chart = px.scatter(
                organized, x="timestamp", y="pollution_score",
                color="pollution_category", color_discrete_map=GROUP_COLORS,
                title="Pollution score over time",
            )
            st.plotly_chart(chart, width="stretch")
            if worst["timestamp"].notna().any():
                st.caption(
                    f"Most polluted readings: from {worst['timestamp'].min()} "
                    f"to {worst['timestamp'].max()}"
                )

    with right:
        if "area" in worst.columns:
            st.subheader("Where did it happen?")
            area_counts = worst["area"].value_counts().reset_index()
            area_counts.columns = ["area", "readings"]
            chart = px.bar(
                area_counts, x="area", y="readings",
                color_discrete_sequence=[GROUP_COLORS["Higher pollution"]],
                title="Areas inside the most polluted group",
            )
            st.plotly_chart(chart, width="stretch")

    st.subheader("Most polluted readings")
    st.dataframe(
        worst.sort_values("pollution_score", ascending=False),
        width="stretch",
    )


# ==========================================
# POLLUTION MAP (WHERE ARE THE POLLUTANTS?)
# ==========================================

elif page == "Pollution Map":

    st.title("Pollution Map")
    st.caption("Shows where each reading was taken and how polluted it was.")

    if df is None:
        st.info(
            "No sensor CSV yet, so this is the base map. "
            "Upload a CSV in the sidebar to see pollution dots."
        )
        e1, e2 = st.columns(2)
        base_lat = e1.number_input("Latitude", value=10.32467, format="%.5f", key="base_lat")
        base_lon = e2.number_input("Longitude", value=123.94361, format="%.5f", key="base_lon")

        base_df = pd.DataFrame({
            "latitude": [base_lat],
            "longitude": [base_lon],
            "place": ["Test location"],
        })
        fig = px.scatter_map(
            base_df, lat="latitude", lon="longitude", hover_name="place",
            center={"lat": base_lat, "lon": base_lon}, zoom=16, height=520,
            map_style="carto-darkmatter",
        )
        fig.update_traces(marker=dict(size=16, color="#22D3EE"))
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
        st.plotly_chart(fig, width="stretch")
        st.caption("Default: Mandaue City Comprehensive National High School.")
        st.stop()

    # Keep only rows with a real GPS point (lat/lon not 0)
    if {"latitude", "longitude"}.issubset(df.columns):
        map_df = clean_gps(df)
    else:
        map_df = df.iloc[0:0]

    has_gps = not map_df.empty

    options = ["pollution_score"] + [c for c in POLLUTANT_COLUMNS if c in df.columns]

    c1, c2 = st.columns(2)
    pollutant = c1.selectbox(
        "Show pollutant", options, format_func=lambda c: POLLUTANT_LABELS.get(c, c)
    )

    if has_gps:
        area_size = c2.select_slider(
            "Area size (meters)", options=[25, 50, 100, 250, 500, 1000], value=100,
            help="QAIDO cuts the map into squares this big and calls each one an area. "
                 "If your CSV has an 'area' column, that is used instead.",
        )

        # Bring in the QAOA group if we have it
        if organized is not None and len(organized) == len(df) and "reading_no" in organized.columns:
            map_df = map_df.merge(
                organized[["reading_no", "pollution_category"]],
                on="reading_no", how="left",
            )

        map_df = add_area_column(map_df, cell_meters=area_size)
        map_df["dot_size"] = map_df[pollutant].fillna(0) - map_df[pollutant].min() + 1

        hover = ["timestamp", "area", find_altitude_column(map_df)] + [
            c for c in POLLUTANT_COLUMNS if c in map_df.columns
        ]
        if "pm25_level" in map_df.columns:
            hover.append("pm25_level")
        if "pollution_category" in map_df.columns:
            hover.append("pollution_category")
        hover = [c for c in hover if c in map_df.columns]

        map_center, map_zoom = map_view(map_df)
        fig = px.scatter_map(
            map_df,
            lat="latitude",
            lon="longitude",
            color=pollutant,
            size="dot_size",
            size_max=22,
            color_continuous_scale="YlOrRd",
            hover_name="area",
            hover_data={c: True for c in hover} | {"dot_size": False},
            center=map_center,
            zoom=map_zoom,
            height=520,
            map_style="carto-darkmatter",
            labels={pollutant: POLLUTANT_LABELS.get(pollutant, pollutant)},
        )
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
        st.plotly_chart(fig, width="stretch")
        st.caption("Bigger and redder dot = more pollution.")

        skipped = len(df) - len(map_df)
        if skipped:
            st.caption(f"{skipped} readings had no GPS signal and are not on the map.")

        area_df = map_df
        area_word = "area"

    else:
        st.warning(
            "No GPS location in this file (lat and lon are 0). Type the test place below "
            "to see your **runs** on the map (or time blocks, if there is no run column)."
        )

        area_df = df.copy()
        if "run" in area_df.columns and area_df["run"].notna().any():
            # Use the run names, like "Clean air" or "Smoke"
            area_df["area"] = area_df["run"].fillna("No name").astype(str)
            area_word = "run"
        else:
            # No run names: cut the readings into 10 time blocks
            blocks = min(10, len(area_df))
            area_df["area"] = [
                f"Part {i * blocks // len(area_df) + 1}" for i in range(len(area_df))
            ]
            area_word = "time block"

        # --- Map from a typed-in location ---
        st.markdown("**Where did you take these readings?** Type the place's location:")
        p1, p2 = st.columns(2)
        place_lat = p1.number_input("Latitude", value=10.32467, format="%.5f")
        place_lon = p2.number_input("Longitude", value=123.94361, format="%.5f")
        st.caption(
            "Default: Mandaue City Comprehensive National High School. "
            "Tip: in Google Maps, right-click a place to copy its numbers."
        )

        pins = area_summary(area_df).reset_index(drop=True)
        # Spread the dots in a small circle (about 40 m) so they don't overlap
        import math
        n_pins = len(pins)
        spread = 0.00036 if n_pins > 1 else 0
        pins["latitude"] = [place_lat + spread * math.sin(2 * math.pi * i / n_pins) for i in range(n_pins)]
        pins["longitude"] = [place_lon + spread * math.cos(2 * math.pi * i / n_pins) for i in range(n_pins)]
        pins["dot_size"] = pins[pollutant].fillna(0) - pins[pollutant].min() + 1

        fig = px.scatter_map(
            pins,
            lat="latitude",
            lon="longitude",
            color=pollutant,
            size="dot_size",
            size_max=30,
            color_continuous_scale="YlOrRd",
            hover_name="area",
            hover_data={"readings": True, pollutant: ":.2f", "dot_size": False,
                        "latitude": False, "longitude": False},
            center={"lat": place_lat, "lon": place_lon},
            zoom=16,
            height=520,
            map_style="carto-darkmatter",
            labels={pollutant: POLLUTANT_LABELS.get(pollutant, pollutant)},
        )
        fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
        st.plotly_chart(fig, width="stretch")
        st.caption(
            f"📌 One dot per {area_word}. The location was typed in by you, "
            "not measured by GPS. The dots are spread out a little so you can see each one."
        )

    # --- Ranking (works with or without GPS) ---
    st.subheader("Which area has the most pollutants?")
    areas = area_summary(area_df).sort_values(pollutant, ascending=False)

    worst = areas.iloc[0]
    where = (
        f", around {worst['latitude']:.5f}, {worst['longitude']:.5f}"
        if has_gps else ""
    )
    st.error(
        f"📍 **{worst['area']}** has the highest "
        f"{POLLUTANT_LABELS.get(pollutant, pollutant)}: **{worst[pollutant]:.2f}** "
        f"(average of {int(worst['readings'])} readings{where})."
    )

    chart = px.bar(
        areas, x="area", y=pollutant, color=pollutant,
        color_continuous_scale="YlOrRd",
        labels={pollutant: POLLUTANT_LABELS.get(pollutant, pollutant), "area": area_word},
        title=f"Each {area_word} ranked from most to least polluted",
    )
    st.plotly_chart(chart, width="stretch")

    if not has_gps:
        areas = areas.drop(columns=["latitude", "longitude"], errors="ignore")
    st.dataframe(areas, width="stretch", hide_index=True)

    # --- Height (useful when the sensor is flying or falling) ---
    alt_col = find_altitude_column(df)
    if alt_col:
        st.subheader("At what height is the pollution?")
        alt_df = df.copy()
        alt_df[alt_col] = pd.to_numeric(alt_df[alt_col], errors="coerce")
        chart = px.scatter(
            alt_df.dropna(subset=[alt_col]),
            x=pollutant, y=alt_col, color=pollutant,
            color_continuous_scale="YlOrRd",
            labels={pollutant: POLLUTANT_LABELS.get(pollutant, pollutant),
                    alt_col: f"Height ({alt_col}, m)"},
            title="Pollution at each height",
        )
        st.plotly_chart(chart, width="stretch")

    if not has_gps:
        areas = areas.drop(columns=["latitude", "longitude"], errors="ignore")
    st.dataframe(areas, width="stretch", hide_index=True)

    # --- Height (useful when the sensor is flying or falling) ---
    alt_col = find_altitude_column(df)
    if alt_col:
        st.subheader("At what height is the pollution?")
        alt_df = df.copy()
        alt_df[alt_col] = pd.to_numeric(alt_df[alt_col], errors="coerce")
        chart = px.scatter(
            alt_df.dropna(subset=[alt_col]),
            x=pollutant, y=alt_col, color=pollutant,
            color_continuous_scale="YlOrRd",
            labels={pollutant: POLLUTANT_LABELS.get(pollutant, pollutant),
                    alt_col: f"Height ({alt_col}, m)"},
            title="Pollution at each height",
        )
        st.plotly_chart(chart, width="stretch")

elif page == "Health Warnings":

    st.title("⚠️ Health Warnings")

    if organized is None or "pollution_category" not in organized.columns:
        st.info("Run the QAOA engine first. Then come back here.")
        st.stop()

    scores = organized.groupby("pollution_category")["pollution_score"].mean()
    if scores.empty:
        st.warning("No groups found yet. Go to QAOA Engine and press RUN again.")
        st.stop()

    worst_name = scores.idxmax()
    worst = organized[organized["pollution_category"] == worst_name]
    others = organized[organized["pollution_category"] != worst_name]

    HEALTH_INFO = {
        "pm25": {
            "name": "PM2.5 (fine dust and smoke)",
            "body": "These tiny particles go deep into your lungs and can even get into your blood. They can cause coughing, a sore throat, trouble breathing and asthma attacks. Over a long time they raise the risk of heart and lung disease.",
            "avoid": [
                "Stay indoors and close the windows and doors.",
                "Use an air purifier with a HEPA filter if you have one.",
                "Do not exercise hard outside. Walk instead of run.",
                "Wear a well-fitted N95 or KN95 mask outside (a cloth mask does not stop it).",
                "Children, older people and people with asthma or heart problems should be extra careful.",
            ],
            "source": "U.S. EPA (2024); WHO (2021)",
        },
        "pm10": {
            "name": "PM10 (dust, pollen, road dust)",
            "body": "These particles get stuck in your nose, throat and upper lungs. They can cause coughing, sneezing, itchy eyes and can make asthma worse.",
            "avoid": [
                "Stay away from dusty roads and building sites.",
                "Close the windows when it is dusty or windy.",
                "Wear an N95 or KN95 mask outside.",
                "Wash your face and hands and drink water after being outside.",
            ],
            "source": "U.S. EPA (2024); WHO (2021)",
        },
        "mq5_adc": {
            "name": "MQ5 gas (LPG, natural gas, methane)",
            "body": "In a small space these gases push out the oxygen in the air. This can cause headache, dizziness, feeling sleepy and feeling sick to your stomach. The biggest danger is fire or explosion.",
            "avoid": [
                "Do NOT light a match, lighter or stove, and do not switch lights or electric things on or off.",
                "Open the windows and doors to let fresh air in.",
                "Turn off the gas tank or gas valve if it is safe to do so.",
                "Leave the area, then call the fire department or your gas supplier.",
            ],
            "source": "UK Health Security Agency (2024)",
        },
        "mq9_adc": {
            "name": "MQ9 gas (carbon monoxide and burnable gases)",
            "body": "Carbon monoxide has no color and no smell. It stops your blood from carrying oxygen. Signs are headache, dizziness, weakness, upset stomach, vomiting, chest pain and confusion. A lot of it can make you pass out or die.",
            "avoid": [
                "Go outside into fresh air right away.",
                "Never run a generator, car, charcoal grill or gas stove inside a closed room.",
                "Open the windows and keep the room well ventilated.",
                "If someone has headache, dizziness or vomiting, get medical help right away.",
                "Put a carbon monoxide alarm at home.",
            ],
            "source": "CDC (n.d.)",
        },
    }

    def pm_level(value, limits):
        names = ["Good", "Moderate", "Unhealthy for sensitive groups",
                 "Unhealthy", "Very unhealthy", "Hazardous"]
        for limit, name in zip(limits, names):
            if value <= limit:
                return name
        return "Hazardous"

    def gas_level(col):
        values = pd.to_numeric(organized[col], errors="coerce").dropna()
        normal = values[values <= values.quantile(0.25)].median()
        times = worst[col].mean() / normal if normal else 1
        if times >= 1.5:
            return "High", times
        if times >= 1.2:
            return "Above normal", times
        return "Normal", times

    checks = []
    for col in [c for c in ["pm25", "pm10", "mq5_adc", "mq9_adc"] if c in worst.columns]:
        avg = pd.to_numeric(worst[col], errors="coerce").mean()
        other_avg = pd.to_numeric(others[col], errors="coerce").mean() if not others.empty else avg
        times_other = avg / other_avg if other_avg else 1

        if col == "pm25":
            level = pm_level(avg, [9.0, 35.4, 55.4, 125.4, 225.4])
            detail = f"{avg:.1f} µg/m³ (WHO says keep the daily average under 15)"
        elif col == "pm10":
            level = pm_level(avg, [54, 154, 254, 354, 424])
            detail = f"{avg:.1f} µg/m³ (WHO says keep the daily average under 45)"
        else:
            level, times_normal = gas_level(col)
            detail = f"{times_normal:.1f}× your normal air reading"

        severity = {
            "Good": 0, "Normal": 0, "Moderate": 1, "Above normal": 1,
            "Unhealthy for sensitive groups": 2, "High": 2, "Unhealthy": 3,
            "Very unhealthy": 4, "Hazardous": 5,
        }[level]
        checks.append((severity, times_other, col, level, detail))

    checks.sort(key=lambda c: (c[0], c[1]), reverse=True)

    for rank, (severity, times_other, col, level, detail) in enumerate(checks):
        info = HEALTH_INFO[col]
        text = (
            f"**{info['name']}: {level}**  \n"
            f"Level: {detail}  \n\n"
            f"**How it affects your body:** {info['body']}  \n\n"
            "**What to do:**  \n" + "  \n".join(f"- {tip}" for tip in info["avoid"])
            + f"  \n\n*Source: {info['source']}*"
        )
        if rank == 0:
            st.markdown("**Highest pollutant in the most polluted group:**")
            if severity >= 2:
                st.error(text)
            elif severity == 1:
                st.warning(text)
            else:
                st.success(text)
        else:
            with st.expander(f"{info['name']}: {level}"):
                st.markdown(text)

    st.caption(
        "MQ5 and MQ9 give raw readings, not exact gas amounts, so their "
        "level is compared with your own cleanest readings. This is a "
        "warning, not a medical test. If you feel sick, get help."
    )

    with st.expander("📚 Sources"):
        st.markdown(
            "- Centers for Disease Control and Prevention. (n.d.). *Carbon monoxide poisoning basics*. https://www.cdc.gov/carbon-monoxide/about/index.html\n"
            "- UK Health Security Agency. (2024). *Liquefied petroleum gas (LPG): General information*. https://www.gov.uk/government/publications/liquefied-petroleum-gas-lpg-health-effects-and-incident-management/liquefied-petroleum-gas-lpg-general-information\n"
            "- U.S. Environmental Protection Agency. (2024). *Final updates to the Air Quality Index (AQI) for particulate matter: Fact sheet*. https://www.epa.gov/system/files/documents/2024-02/pm-naaqs-air-quality-index-fact-sheet.pdf\n"
            "- World Health Organization. (2021). *WHO global air quality guidelines*. https://www.ncbi.nlm.nih.gov/books/NBK574591/"
        )


#  ==========================================
# SENSOR MONITORING
# ==========================================

elif page == "Sensor Monitoring":

    st.title("Sensor Monitoring")

    st.caption(
        "Current CSV-based sensor readings. "
        "Live ESP32 streaming will be integrated later."
    )

    sensor_columns = ["mq5_adc", "mq9_adc", "pm25", "pm10"]

    cols = st.columns(4)

    for i, sensor in enumerate(sensor_columns):
        if sensor in df.columns:
            latest = pd.to_numeric(df[sensor], errors="coerce").dropna()
            value = latest.iloc[-1] if not latest.empty else 0
            cols[i].metric(sensor.upper(), f"{value:.2f}")

    st.subheader("Sensor Reading History")

    selected_sensor = st.selectbox("Select sensor", sensor_columns)

    if selected_sensor in df.columns:
        chart = px.line(df, x="timestamp", y=selected_sensor, markers=True,
                        title=f"{selected_sensor.upper()} history")
        st.plotly_chart(chart, width="stretch")

    st.dataframe(df, width="stretch")

# ==========================================
# LIVE WIND
# ==========================================

elif page == "Live Wind":

    import json as wind_json
    import urllib.request
    import plotly.graph_objects as go

    st.title("🧭 Live Wind Compass")
    st.caption("Live wind from Open-Meteo (free, no key). It updates by itself every 5 minutes.")

    # Use the last good GPS point from the CSV. If GPS is 0,0, use Cebu City.
    wind_lat, wind_lon, place = 10.3157, 123.8854, "Cebu City (default, no GPS in CSV)"
    if {"latitude", "longitude"}.issubset(df.columns):
        gps = df[["latitude", "longitude"]].apply(pd.to_numeric, errors="coerce").dropna()
        gps = gps[(gps["latitude"] != 0) & (gps["longitude"] != 0)]
        if not gps.empty:
            wind_lat = float(gps["latitude"].iloc[-1])
            wind_lon = float(gps["longitude"].iloc[-1])
            place = "your CanSat's last GPS point"

    @st.cache_data(ttl=300)
    def get_wind(lat, lon):
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat:.4f}&longitude={lon:.4f}"
            "&current=wind_speed_10m,wind_direction_10m,wind_gusts_10m"
            "&wind_speed_unit=kmh&timezone=auto"
        )
        with urllib.request.urlopen(url, timeout=10) as reply:
            return wind_json.loads(reply.read().decode())["current"]

    def direction_name(deg):
        names = ["North", "North-East", "East", "South-East",
                 "South", "South-West", "West", "North-West"]
        return names[round(deg / 45) % 8]

    @st.fragment(run_every=300)
    def wind_compass():
        try:
            wind = get_wind(wind_lat, wind_lon)
        except Exception as error:
            st.error(f"Could not get live wind right now. Try again later. ({error})")
            return

        speed = float(wind["wind_speed_10m"])
        gust = float(wind.get("wind_gusts_10m") or 0)
        came_from = float(wind["wind_direction_10m"])
        goes_to = (came_from + 180) % 360

        c1, c2, c3 = st.columns(3)
        c1.metric("Wind speed", f"{speed:.1f} km/h")
        c2.metric("Gusts", f"{gust:.1f} km/h")
        c3.metric("Comes from", f"{direction_name(came_from)} ({came_from:.0f}°)")

        # The arrow shows where the wind (and the pollution) is blowing TO
        fig = go.Figure()
        fig.add_trace(go.Scatterpolar(
            r=[0, 1], theta=[goes_to, goes_to], mode="lines+markers",
            line=dict(color="#22D3EE", width=6),
            marker=dict(symbol="arrow", size=[0, 28], angleref="previous", color="#22D3EE"),
            hoverinfo="skip",
        ))
        fig.update_layout(
            showlegend=False, height=420,
            margin=dict(l=40, r=40, t=30, b=30),
            paper_bgcolor="rgba(0,0,0,0)",
            polar=dict(
                bgcolor="rgba(15,23,42,0.6)",
                radialaxis=dict(range=[0, 1.1], visible=False),
                angularaxis=dict(
                    direction="clockwise", rotation=90,
                    tickvals=[0, 45, 90, 135, 180, 225, 270, 315],
                    ticktext=["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
                    tickfont=dict(size=16, color="#E2E8F0"),
                ),
            ),
        )
        st.plotly_chart(fig, width="stretch")

        st.info(
            f"The wind comes from the **{direction_name(came_from)}** and blows "
            f"toward the **{direction_name(goes_to)}** at **{speed:.1f} km/h**. "
            "Pollution in the air moves the same way as the arrow."
        )
        st.caption(
            f"Location: {place} ({wind_lat:.4f}, {wind_lon:.4f}). "
            f"Weather time: {wind.get('time', '')}. Data: Open-Meteo.com"
        )

    wind_compass()


# ==========================================
# DATA ORGANIZER
# ==========================================

elif page == "Data Organizer":

    st.title("Sensor Data Organizer")

    st.subheader("Original Sensor Dataset")
    st.dataframe(df, width="stretch")

    if organized is not None:
        st.subheader("Organized Dataset")
        st.dataframe(organized, width="stretch")

        st.download_button(
            label="Download Organized CSV",
            data=OUTPUT_CSV.read_bytes(),
            file_name="organized_sensor_data.csv",
            mime="text/csv"
        )
    else:
        st.info("Run the QAOA engine to generate organized results.")

    st.download_button(
        label="Download Original CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="sensor_data.csv",
        mime="text/csv"
    )