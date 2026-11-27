"""Plot several prefix_attribution.py curves on one chart (events-to-attribution).

prefix_attribution.py writes one CSV per run. This overlays them so the axes can be
compared directly, on ONE y-axis (balanced accuracy), each with its own chance line.

    python research/plot_prefix.py \\
        --curve prefix_curve.csv:"Harness (all events)":0.25 \\
        --curve prefix_harness_skip.csv:"Harness (after login preamble)":0.25:15 \\
        --curve prefix_model.csv:"Model":0.5 \\
        -o figures/prefix_axes.png

--curve FILE:LABEL:CHANCE[:XSHIFT]
  CHANCE  1 / number of classes for that run (0.25 for 4-class harness, 0.5 for model).
  XSHIFT  events to add to the x axis. A run made with --skip-first N counts events
          AFTER the first N, so give it :N to plot it by events from session start --
          otherwise it would look N events faster than it is.

The "full session" point is drawn as a marker at the right edge, not on the log axis.
Bands are 95% bootstrap intervals of the out-of-fold predictions (they do not include
model-refitting variance). Needs matplotlib (research/requirements.txt).
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Validated colour-vision-safe categorical slots (blue, orange, aqua); the aqua is
# below 3:1 on the surface, so every curve is also direct-labelled.
COLORS = ["#2a78d6", "#eb6834", "#1baf7a"]
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e3e2de", "#fcfcfb"


def parse(spec):
    parts = spec.split(":")
    if len(parts) < 3:
        sys.exit(f"--curve needs FILE:LABEL:CHANCE[:XSHIFT], got {spec!r}")
    # A Windows path starts "C:\" -- rejoin the drive letter if the first part is 1 char
    if len(parts[0]) == 1 and len(parts) >= 4:
        parts = [parts[0] + ":" + parts[1]] + parts[2:]
    file, label, chance = parts[0], parts[1], float(parts[2])
    shift = int(parts[3]) if len(parts) > 3 else 0
    return file, label, chance, shift


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--curve", action="append", required=True)
    ap.add_argument("-o", "--out", default="figures/prefix_axes.png")
    ap.add_argument("--title", default="How many events before the site can tell?")
    a = ap.parse_args()
    if len(a.curve) > len(COLORS):
        sys.exit(f"at most {len(COLORS)} curves (validated palette slots)")

    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
        "text.color": INK, "font.size": 11})
    fig, ax = plt.subplots(figsize=(9, 5))

    xmax_num = 0
    chance_done = set()
    # staggered label offsets (points) so curves that end close together never overprint
    offsets = [(-4, 10), (-4, -24), (-4, 10)]
    for (spec, color), off in zip(zip(a.curve, COLORS), offsets):
        file, label, chance, shift = parse(spec)
        d = pd.read_csv(file)
        full = d[d["k"].astype(str) == "full"]
        d = d[d["k"].astype(str) != "full"].copy()
        d["x"] = d["k"].astype(int) + shift
        ax.fill_between(d["x"], d["lo"], d["hi"], color=color, alpha=0.15, linewidth=0)
        ax.plot(d["x"], d["ba"], color=color, linewidth=2, marker="o", markersize=6,
                markeredgecolor=SURFACE, markeredgewidth=1.5, label=label)
        xmax_num = max(xmax_num, d["x"].max())
        if len(full):
            ax.axhline(float(full.iloc[0]["ba"]), color=color, linestyle=(0, (2, 3)),
                       linewidth=1, alpha=0.7)
        if chance not in chance_done:
            chance_done.add(chance)
            ax.axhline(chance, color=MUTED, linestyle=(0, (4, 3)), linewidth=1.1)
            ax.text(0.99, chance + 0.012, f"chance {chance:.2f}", color=MUTED, fontsize=8.5,
                    ha="right", transform=ax.get_yaxis_transform())
        # direct label at the last plotted point (high end) -- never a legend alone
        last = d.iloc[-1]
        ax.annotate(label, (last["x"], last["ba"]), textcoords="offset points",
                    xytext=off, ha="right", color=INK, fontsize=9, fontweight="bold")

    ax.set_xscale("log")
    ax.set_xlabel("Events observed from session start (log scale)")
    ax.set_ylabel("Balanced accuracy (out-of-fold)")
    ax.set_ylim(0.2, 1.1)
    ax.grid(color=GRID, linewidth=0.6)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_title(a.title, loc="left", fontsize=13, fontweight="bold")
    ax.legend(loc="center right", bbox_to_anchor=(1.0, 0.42), frameon=False, fontsize=9)
    fig.text(0.01, -0.03,
             "Replay of each session's first k events, retrained per k. Not a sequential "
             "test: no false-positive guarantee across repeated looks. Dotted line: that "
             "run's full-session score.", fontsize=8, color=MUTED)

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=200, bbox_inches="tight")
    print("wrote", out)


if __name__ == "__main__":
    main()
