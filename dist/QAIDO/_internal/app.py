import runpy
from io import StringIO
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import subprocess
import sys

import pandas as pd
import plotly.express as px
import streamlit as st


# ==========================================
# QAIDO APPLICATION PATHS
# ==========================================
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
APP_CODE_DIR = Path(__file__).resolve().parent

if getattr(sys, "frozen", False):
    USER_DATA_DIR = Path(sys.executable).resolve().parent / "QAIDO_data"
else:
    USER_DATA_DIR = APP_CODE_DIR

DATA_DIR = USER_DATA_DIR / "data"

INPUT_CSV = DATA_DIR / "sensor_data.csv"
OUTPUT_CSV = USER_DATA_DIR / "organized_sensor_data.csv"

QAOA_SCRIPT = APP_CODE_DIR / "qaoa_test.py"

DATA_DIR.mkdir(parents=True, exist_ok=True)

st.set_page_config(
    page_title="QAIDO | Quantum Data Organizer",
    page_icon="⚛️",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def load_sensor_data(path):
    if not path.exists() or path.stat().st_size == 0:
        return None

    try:
        return pd.read_csv(path)
    except Exception as error:
        st.error(f"Could not read CSV: {error}")
        return None


def get_numeric_average(df, column):
    if column not in df.columns:
        return 0

    values = pd.to_numeric(df[column], errors="coerce")
    return values.mean()


def run_qaoa():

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
                        run_name="__main__"
                    )

        st.session_state["qaoa_stdout"] = stdout_buffer.getvalue()
        st.session_state["qaoa_stderr"] = stderr_buffer.getvalue()
        st.session_state["qaoa_returncode"] = 0

        st.success("QAOA execution completed!")

    except Exception as error:

        st.session_state["qaoa_stdout"] = stdout_buffer.getvalue()
        st.session_state["qaoa_stderr"] = (
            stderr_buffer.getvalue() + "\n" + str(error)
        )
        st.session_state["qaoa_returncode"] = 1

        st.error("QAOA execution failed. Check the engine output.")

    st.session_state["qaoa_stdout"] = st.session_state.get("qaoa_stdout", "")
    st.session_state["qaoa_stderr"] = st.session_state.get("qaoa_stderr", "")
    st.session_state["qaoa_returncode"] = st.session_state.get("qaoa_returncode", 1)

    if st.session_state.get("qaoa_returncode", 1) == 0:
        st.success("QAOA execution completed!")
    else:
        st.error("QAOA execution failed. Check the engine output.")


# ==========================================
# APPLICATION HEADER
# ==========================================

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

st.sidebar.title("QAIDO NAVIGATION")

page = st.sidebar.radio(
    "Select module",
    [
        "Dashboard",
        "QAOA Engine",
        "Sensor Monitoring",
        "GPS Mapping",
        "Data Organizer"
    ]
)

st.sidebar.divider()

st.sidebar.caption("SYSTEM INFORMATION")
st.sidebar.write("Engine: Qiskit")
st.sidebar.write("Interface: Streamlit")
st.sidebar.write("Mode: Local simulation")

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
        uploaded_df = pd.read_csv(uploaded_file)

        required_columns = [
            "timestamp",
            "pm25",
            "pm10",
            "mq5_adc",
            "mq9_adc"
        ]

        missing = [
            col for col in required_columns
            if col not in uploaded_df.columns
        ]

        if missing:
            st.sidebar.error(
                "Missing columns: " + ", ".join(missing)
            )
        else:
            uploaded_file.seek(0)
            INPUT_CSV.write_bytes(uploaded_file.getvalue())
            st.sidebar.success("CSV uploaded successfully!")

    except Exception as error:
        st.sidebar.error(f"Upload error: {error}")


# ==========================================
# LOAD DATA
# ==========================================
st.write("DEBUG - BASE_DIR:", str(BASE_DIR))
st.write("DEBUG - DATA_DIR:", str(DATA_DIR))
st.write("DEBUG - INPUT_CSV:", str(INPUT_CSV))
st.write("DEBUG - CSV EXISTS:", INPUT_CSV.exists())
st.write("DEBUG - CSV SIZE:", INPUT_CSV.stat().st_size if INPUT_CSV.exists() else "MISSING")
# LOAD DATA

df = load_sensor_data(INPUT_CSV)
if df is None:
    st.warning(
        "No sensor dataset found. Upload a CSV file "
        "or place sensor_data.csv inside the data folder."
    )
    st.stop()

if "timestamp" in df.columns:
    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        errors="coerce"
    )


# ==========================================
# DASHBOARD
# ==========================================

if page == "Dashboard":

    st.title("Environmental Dashboard")
    st.caption("Overview of QAIDO sensor data and pollution organization.")

    total_records = len(df)
    average_pm25 = get_numeric_average(df, "pm25")
    average_pm10 = get_numeric_average(df, "pm10")

    group_count = (
        df["qaido_group"].nunique()
        if "qaido_group" in df.columns
        else 0
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Sensor Records", total_records)
    col2.metric("Average PM2.5", f"{average_pm25:.2f}")
    col3.metric("Average PM10", f"{average_pm10:.2f}")
    col4.metric("QAOA Groups", group_count)

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("PM2.5 Readings")

        if "pm25" in df.columns:
            chart = px.line(
                df,
                x="timestamp",
                y="pm25",
                markers=True,
                title="PM2.5 over time"
            )
            st.plotly_chart(chart, width="stretch")

    with right:
        st.subheader("PM10 Readings")

        if "pm10" in df.columns:
            chart = px.line(
                df,
                x="timestamp",
                y="pm10",
                markers=True,
                title="PM10 over time"
            )
            st.plotly_chart(chart, width="stretch")

    st.subheader("Recent Sensor Records")
    st.dataframe(df.tail(10), width="stretch")


# ==========================================
# QAOA ENGINE
# ==========================================

elif page == "QAOA Engine":

    st.title("Quantum Optimization Engine")

    st.write(
        "Execute your existing QAOA program using the selected "
        "sensor dataset."
    )

    st.info(
        "The interface runs qaoa_test.py without replacing "
        "your existing QAOA functions."
    )

    if st.button("RUN QAOA OPTIMIZATION", type="primary"):
        run_qaoa()

    if "qaoa_returncode" in st.session_state:

        if st.session_state["qaoa_returncode"] == 0:

            if OUTPUT_CSV.exists():
                st.success("Organized sensor data was generated.")

            st.subheader("Quantum Engine Output")

            st.code(
                st.session_state.get("qaoa_stdout", ""),
                language="text"
            )

        else:
            st.error("The QAOA program returned an error.")

            st.code(
                st.session_state.get("qaoa_stderr", ""),
                language="text"
            )

    if OUTPUT_CSV.exists():
        result_df = load_sensor_data(OUTPUT_CSV)

        if result_df is not None:
            st.subheader("Latest Organized Results")
            st.dataframe(result_df, width="stretch")


# ==========================================
# SENSOR MONITORING
# ==========================================

elif page == "Sensor Monitoring":

    st.title("Sensor Monitoring")

    st.caption(
        "Current CSV-based sensor readings. "
        "Live ESP32 streaming will be integrated later."
    )

    sensor_columns = [
        "mq5_adc",
        "mq9_adc",
        "pm25",
        "pm10"
    ]

    cols = st.columns(4)

    for i, sensor in enumerate(sensor_columns):
        if sensor in df.columns:
            latest = pd.to_numeric(
                df[sensor],
                errors="coerce"
            ).dropna()

            value = latest.iloc[-1] if not latest.empty else 0

            cols[i].metric(
                sensor.upper(),
                f"{value:.2f}"
            )

    st.subheader("Sensor Reading History")

    selected_sensor = st.selectbox(
        "Select sensor",
        sensor_columns
    )

    if selected_sensor in df.columns:
        chart = px.line(
            df,
            x="timestamp",
            y=selected_sensor,
            markers=True,
            title=f"{selected_sensor.upper()} history"
        )

        st.plotly_chart(chart, width="stretch")

    st.dataframe(df, width="stretch")


# ==========================================
# GPS MAPPING
# ==========================================

elif page == "GPS Mapping":

    st.title("Sensor GPS Mapping")

    if {"latitude", "longitude"}.issubset(df.columns):

        map_df = df.copy()

        map_df["latitude"] = pd.to_numeric(
            map_df["latitude"],
            errors="coerce"
        )

        map_df["longitude"] = pd.to_numeric(
            map_df["longitude"],
            errors="coerce"
        )

        map_df = map_df.dropna(
            subset=["latitude", "longitude"]
        )

        if not map_df.empty:
            st.map(
                map_df,
                latitude="latitude",
                longitude="longitude",
                size=30
            )

            st.subheader("GPS Coordinates")
            st.dataframe(
                map_df[
                    ["timestamp", "latitude", "longitude"]
                ],
                width="stretch"
            )
        else:
            st.warning("No valid GPS coordinates found.")

    else:
        st.warning("Latitude and longitude columns are missing.")


# ==========================================
# DATA ORGANIZER
# ==========================================

elif page == "Data Organizer":

    st.title("Sensor Data Organizer")

    st.subheader("Original Sensor Dataset")
    st.dataframe(df, width="stretch")

    if OUTPUT_CSV.exists():

        organized = load_sensor_data(OUTPUT_CSV)

        if organized is not None:

            st.subheader("Organized Dataset")
            st.dataframe(
                organized,
                width="stretch"
            )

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
        data=INPUT_CSV.read_bytes(),
        file_name="sensor_data.csv",
        mime="text/csv"
    )
