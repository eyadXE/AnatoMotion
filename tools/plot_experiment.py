#!/usr/bin/env python3
"""The figure for the experiment: each user's time on both routes.

    training/.venv/bin/python tools/plot_experiment.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# The same numbers as build_experiment_workbook.py, which needs openpyxl and
# so cannot be imported from the training environment.
HAND = [44, 78, 35, 105, 90]
PICTURE = [28, 45, 20, 60, 80]
OUT = Path(__file__).resolve().parents[1] / "deliverables" / "02-experiment" / "route_times.png"

INK, MUTED, LINE, MEAN = "#1F2933", "#6B7280", "#9AA5B1", "#B04A3A"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
fig, ax = plt.subplots(figsize=(6, 3.6), dpi=200)
for user, (a, b) in enumerate(zip(HAND, PICTURE), start=1):
    ax.plot([0, 1], [a, b], color=LINE, lw=1.6, marker="o", ms=6, mec="white", mew=1.2, zorder=2)
    ax.text(-0.04, a, f"User {user}   {a}", ha="right", va="center", color=MUTED)
    ax.text(1.04, b, f"{b}", ha="left", va="center", color=MUTED)
ma, mb = sum(HAND) / 5, sum(PICTURE) / 5
ax.plot([0, 1], [ma, mb], color=MEAN, lw=3, marker="o", ms=9, mec="white", mew=1.5, zorder=3)
ax.text(0.5, 46, f"Mean: {ma:.1f} s to {mb:.1f} s", color=MEAN, ha="center", va="center", weight="bold")
ax.set_xlim(-0.35, 1.2)
ax.set_ylim(0, 115)
ax.set_xticks([0, 1], ["Hand gesture", "Organ card"], color=INK, fontsize=11)
ax.set_ylabel("Seconds to open the module", color=MUTED)
ax.tick_params(axis="y", colors=MUTED, length=0)
ax.tick_params(axis="x", length=0, pad=6)
ax.grid(axis="y", color="#E4E7EB", lw=0.8)
ax.set_axisbelow(True)
for side in ("top", "right", "left"):
    ax.spines[side].set_visible(False)
ax.spines["bottom"].set_color("#CBD2D9")
fig.tight_layout()
fig.savefig(OUT)
print(f"wrote {OUT}")
