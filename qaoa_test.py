import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qiskit import QuantumCircuit
from qiskit.primitives import StatevectorSampler


import sys
from pathlib import Path

# ==========================================
# QAIDO FILE PATHS
# ==========================================

APP_CODE_DIR = Path(__file__).resolve().parent

if getattr(sys, "frozen", False):
    USER_DATA_DIR = Path(sys.executable).resolve().parent / "QAIDO_data"
else:
    USER_DATA_DIR = APP_CODE_DIR

INPUT_CSV = USER_DATA_DIR / "data" / "sensor_data.csv"
OUTPUT_CSV = USER_DATA_DIR / "organized_sensor_data.csv"
# ==========================================
# QAIDO: SENSOR DATA INPUT
# ==========================================

print("Loading sensor data...")
df = pd.read_csv("data/sensor_data.csv")
if not INPUT_CSV.exists():
    raise FileNotFoundError(
        f"Sensor CSV not found: {INPUT_CSV}"
    )

df = pd.read_csv(INPUT_CSV)
df = pd.read_csv(INPUT_CSV, sep=None, engine="python")
df.columns = [str(c).strip().lower() for c in df.columns]
df = df.rename(columns={"mq5": "mq5_adc", "mq9": "mq9_adc"})
if "timestamp" not in df.columns:
    df["timestamp"] = df["time_s"] if "time_s" in df.columns else range(len(df))
df = df.head(10)
print("\nCSV successfully loaded!")
print(df.head())
print("\nRows:", len(df))
print("Columns:", list(df.columns))

# Each sensor reading becomes one record
records = df["timestamp"].astype(str).tolist()

# Pollution-related sensor features
feature_columns = [
    "pm25",
    "pm10",
    "mq5_adc",
    "mq9_adc",
    "temp",
    "press",
    "rel_alt"
]

# Convert selected columns to numeric values
features = df[feature_columns].apply(
    pd.to_numeric,
    errors="coerce"
)

# Replace missing values with each column's median
features = features.fillna(features.median())

# If an entire feature column is missing, use zero
features = features.fillna(0)

# Convert data into a NumPy array
X = features.to_numpy(dtype=float)

# Standardize the sensor readings
means = X.mean(axis=0)
stds = X.std(axis=0)

stds[stds == 0] = 1

X_scaled = (X - means) / stds

# ==========================================
# BUILD SIMILARITY MATRIX
# ==========================================

n = len(records)

distances = np.zeros((n, n))

for i in range(n):
    for j in range(n):

        distances[i, j] = np.linalg.norm(
            X_scaled[i] - X_scaled[j]
        )

# Calculate similarity scale
positive_distances = distances[
    distances > 1e-12
]

sigma = (
    np.median(positive_distances)
    if len(positive_distances) > 0
    else 1.0
)

# Convert distance into similarity
W = np.exp(
    -(distances ** 2) / (2 * sigma ** 2)
)

np.fill_diagonal(W, 0)

print("\nLoaded Sensor Records:")
print(df)

print("\nSimilarity Matrix:")
print(np.round(W, 3))

print("\nNumber of records:", len(records))

def build_qubo(W, penalty=2.0):

    n = len(W)

    # Initialize QUBO matrix
    Q = np.zeros((n, n))

    # Similarity objective
    for i in range(n):
        for j in range(i + 1, n):

            weight = W[i, j]

            Q[i, i] += weight
            Q[j, j] += weight

            Q[i, j] -= 2 * weight

    # Balance penalty
    for i in range(n):
        Q[i, i] += penalty * (1 - n)

        for j in range(i + 1, n):
            Q[i, j] += 2 * penalty

    return Q


Q = build_qubo(W)

print("\nQUBO Matrix:")
print(Q)

def qubo_to_ising(Q):

    n = len(Q)

    h = np.zeros(n)
    J = {}

    # Single-qubit Z coefficients
    for i in range(n):

        h[i] -= Q[i, i] / 2

    # Two-qubit ZZ coefficients
    for i in range(n):

        for j in range(i + 1, n):

            value = Q[i, j]

            h[i] -= value / 4
            h[j] -= value / 4

            if abs(value) > 1e-12:
                J[(i, j)] = value / 4

    return h, J


h, J = qubo_to_ising(Q)

print("\nIsing coefficients:")
print("h =", h)
print("J =", J)


def create_qaoa_circuit(h, J, gamma, beta):

    n = len(h)

    qc = QuantumCircuit(n)

    # 1. Initial superposition
    for q in range(n):
        qc.h(q)

    # 2. Cost Hamiltonian
    for q in range(n):

        qc.rz(
            2 * gamma * h[q],
            q
        )

    # 3. Interaction Hamiltonian
    for (i, j), weight in J.items():

        qc.rzz(
            2 * gamma * weight,
            i,
            j
        )

    # 4. Mixer Hamiltonian
    for q in range(n):

        qc.rx(
            2 * beta,
            q
        )

    # 5. Measurement
    qc.measure_all()

    return qc


gamma = 0.7
beta = 0.4

qc = create_qaoa_circuit(
    h,
    J,
    gamma,
    beta
)

print("\nQAOA Circuit:")
print(qc.draw())


# Initialize quantum sampler
sampler = StatevectorSampler(
    default_shots=4096
)

# Execute QAOA circuit
job = sampler.run(
    [qc],
    shots=4096
)

# Retrieve results
result = job.result()

# Extract measurement counts
counts = result[0].data.meas.get_counts()

print("\nQUANTUM MEASUREMENT RESULTS:")

for bitstring, frequency in sorted(counts.items()):
    print(bitstring, ":", frequency)


def decode_assignment(bitstring):

    # Convert Qiskit's displayed order to q0, q1, q2, q3
    bits = bitstring.replace(" ", "")[::-1]

    assignments = {}

    for i, bit in enumerate(bits):

        group = "Group A" if bit == "0" else "Group B"

        assignments[records[i]] = group

    return assignments


# Find the most frequently measured assignment
best_bitstring = max(counts, key=counts.get)

assignments = decode_assignment(best_bitstring)

print("\nBEST SAMPLED ASSIGNMENT:")

for student, group in assignments.items():

    print(student, "->", group)


def calculate_energy(bits, Q):

    energy = 0.0

    for i in range(len(bits)):

        energy += Q[i, i] * bits[i]

        for j in range(i + 1, len(bits)):

            energy += Q[i, j] * bits[i] * bits[j]

    return energy


# ==========================================
# SELECT LOWEST-ENERGY QUANTUM RESULT
# ==========================================

def get_bits(bitstring):
    return [
        int(x)
        for x in bitstring.replace(" ", "")[::-1]
    ]

# Evaluate every measured candidate
energies = {}

for bitstring in counts:

    candidate_bits = get_bits(bitstring)

    energies[bitstring] = calculate_energy(
        candidate_bits,
        Q
    )

# Select the candidate with minimum energy
best_bitstring = min(
    energies,
    key=energies.get
)

bits = get_bits(best_bitstring)

assignments = decode_assignment(best_bitstring)

energy = energies[best_bitstring]

print("\nBEST QUANTUM ASSIGNMENT:")

for record, group in assignments.items():
    print(record, "->", group)

print("\nOPTIMIZATION ENERGY:", energy)
print("GROUP A:", bits.count(0))
print("GROUP B:", bits.count(1))
 
# ==========================================
# POLLUTION GROUP ANALYSIS
# ==========================================

df["qaido_group"] = [
    assignments[record]
    for record in records
]

# Calculate average PM2.5 and PM10 per group
group_pollution = df.groupby("qaido_group")[
    ["pm25", "pm10"]
].mean()

print("\nGROUP POLLUTION SUMMARY:")
print(group_pollution)

# Identify which group has higher average particulate readings
group_scores = (
    group_pollution["pm25"] +
    group_pollution["pm10"]
) / 2

higher_group = group_scores.idxmax()
lower_group = group_scores.idxmin()

df["pollution_category"] = df["qaido_group"].apply(
    lambda group:
        "Higher pollution"
        if group == higher_group
        else "Lower pollution"
)

# Sort records by pollution category and timestamp
from qaido_utils import add_pollution_columns
df = add_pollution_columns(df)
organized_df = df.sort_values(
    by=["pollution_category", "timestamp"]
)

# Export organized data
organized_df.to_csv(
    OUTPUT_CSV,
    index=False
)


print("\nQAIDO ORGANIZED SENSOR DATA:")
print(organized_df)

print("\nSaved: organized_sensor_data.csv")


# Decode the best sampled bitstring
bits = [
    int(x)
    for x in best_bitstring.replace(" ", "")[::-1]
]

energy = calculate_energy(bits, Q)

print("\nOPTIMIZATION ENERGY:", energy)
print("GROUP A:", bits.count(0))
print("GROUP B:", bits.count(1))
