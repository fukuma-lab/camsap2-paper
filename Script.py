import sys
import os
import numpy as np
import pandas as pd
import re
from collections import defaultdict
from scipy.optimize import leastsq


# =========================
# CHECK ARGUMENTS
# =========================

if len(sys.argv) != 4:
    print("Usage:")
    print("python script.py input.txt output.xlsx nm_per_pixel")
    sys.exit(1)

input_file = sys.argv[1]
output_file = sys.argv[2]
NM_PER_PIXEL = float(sys.argv[3])


# =========================
# PATH PARSER
# =========================

def parse_path_file(txt_file_path):
    path_points = {}
    with open(txt_file_path, 'r') as f:
        lines = f.readlines()

    for line in lines:
        if not line.strip():
            continue

        parts = line.strip().split(",")
        if len(parts) < 3:
            continue

        name, x, y = parts[:3]
        path_name = name.rsplit("_", 1)[0]
        point = (float(x), float(y))

        path_points.setdefault(path_name, []).append(point)

    return path_points


# =========================
# PATH LENGTH (nm)
# =========================

def calculate_path_length_linear_interp(points_nm, num_points=1000):
    points = np.array(points_nm)
    if len(points) < 2:
        return 0.0

    deltas = np.diff(points, axis=0)
    seg_lengths = np.hypot(deltas[:, 0], deltas[:, 1])
    distances = np.concatenate([[0], np.cumsum(seg_lengths)])
    total_length = distances[-1]

    if total_length == 0:
        return 0.0

    uniform_distances = np.linspace(0, total_length, num_points)
    x_interp = np.interp(uniform_distances, distances, points[:, 0])
    y_interp = np.interp(uniform_distances, distances, points[:, 1])

    interp_points = np.column_stack((x_interp, y_interp))
    deltas_interp = np.diff(interp_points, axis=0)

    return np.sum(np.hypot(deltas_interp[:, 0], deltas_interp[:, 1]))


# =========================
# CIRCLE FITTING
# =========================

def calc_R(xc, yc, x, y):
    return np.sqrt((x - xc)**2 + (y - yc)**2)

def f_2(c, x, y):
    Ri = calc_R(*c, x, y)
    return Ri - Ri.mean()

def fit_circle(x, y):
    center, _ = leastsq(f_2, (np.mean(x), np.mean(y)), args=(x, y))
    xc, yc = center
    Ri = calc_R(xc, yc, np.array(x), np.array(y))
    return xc, yc, Ri.mean()


# =========================
# PROCESS FILE
# =========================

def process_file(txt_path):

    # ---- LENGTH ----
    path_data_px = parse_path_file(txt_path)

    path_data_nm = {
        k: [(x*NM_PER_PIXEL, y*NM_PER_PIXEL) for (x, y) in v]
        for k, v in path_data_px.items()
    }

    lengths = {k: calculate_path_length_linear_interp(v) for k, v in path_data_nm.items()}

    # ---- CURVATURE ----
    raw_data = pd.read_csv(txt_path, header=None)
    paths = defaultdict(list)

    for _, row in raw_data.iterrows():
        match = re.match(r"(seg_\d+path)", str(row[0]))
        if match:
            paths[match.group(1)].append(
                (float(row[1])*NM_PER_PIXEL, float(row[2])*NM_PER_PIXEL)
            )

    curvatures = {}
    for path, pts in paths.items():
        if len(pts) >= 3:
            x, y = zip(*pts)
            _, _, R = fit_circle(x, y)
            if R > 0:
                curvatures[path] = 1.0 / R

    # ---- MERGE ----
    records = []
    for seg in lengths:
        L = lengths.get(seg, 0)
        if L == 0:
            continue
        C = curvatures.get(seg, None)
        records.append([seg, L, C])

    df = pd.DataFrame(records, columns=["Segment", "Length_nm", "Curvature_1_per_nm"])
    df["seg_num"] = df["Segment"].str.extract(r"seg_(\d+)").astype(int)
    df = df.sort_values("seg_num").drop(columns="seg_num")

    return df


# =========================
# RUN
# =========================

print("Processing:", input_file)

df_result = process_file(input_file)

df_result.to_excel(output_file, index=False)

print("Done!")
print("Saved to:", output_file)
print("Total segments:", len(df_result))