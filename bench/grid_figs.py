#!/usr/bin/env python3
"""
Grid-resolution scaling figures (paper §B): error / hit-rate / latency
versus cell pitch, from the 48-session L1--L6 sweep CSVs plus the
pursuit 8x16 reference pair of §4.

Reproduces figures/grid_curve.png, grid_class.png, grid_latency.png.

Degrees use the exact visual-angle formula atan(px / px_per_cm / dist)
when --px-per-cm is given, else each CSV header's nominal linear px/deg.

Usage:
    python3 bench/grid_figs.py --data-dir gaze_result \
        --ref-fm gaze_result/benchmark_facemesh_pursuit_2026-06-08-04-55-19.csv \
        --ref-wg gaze_result/benchmark_webgazer_pursuit_2026-06-08-04-47-22.csv \
        --px-per-cm 62.5 --dist-cm 60 --band-deg 4.6 \
        --out-dir paper_MICCAI_overleaf/figures
"""

from __future__ import annotations

import argparse
import math
import re
import statistics as st
import sys
from pathlib import Path

import matplotlib.pyplot as plt

LEVELS = ["1x2", "2x4", "3x6", "4x8", "6x12", "8x16"]
FM_COLOR = "#1b7837"
WG_COLOR = "#762a83"
# WebGazer L4 runs degraded by transient host-CPU contention: excluded
# from the plotted median, shown as faint x markers (see paper §B).
CONTENTION_MS = {48.0, 60.0}


def parse_meta(path: Path) -> dict[str, str]:
    meta: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line.startswith("# ") and "," in line:
            k, _, v = line[2:].partition(",")
            meta[k.strip()] = v.strip()
        elif line and not line.startswith("#"):
            break
    return meta


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ref-fm", type=Path, required=True,
                   help="FaceMesh pursuit 8x16 reference CSV (§4 baseline).")
    p.add_argument("--ref-wg", type=Path, required=True,
                   help="WebGazer pursuit 8x16 reference CSV (§4 baseline).")
    p.add_argument("--px-per-cm", type=float, default=None)
    p.add_argument("--dist-cm", type=float, default=60.0)
    p.add_argument("--band-deg", type=float, default=None,
                   help="Shaded between-run variability band height (deg).")
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()

    def to_deg(px: float, pxdeg: float) -> float:
        if args.px_per_cm is not None:
            return math.degrees(math.atan((px / args.px_per_cm) / args.dist_cm))
        return px / pxdeg

    # ---- Collect the 48 grid-sweep sessions ---------------------------
    runs: dict[tuple[str, str], list[dict[str, float]]] = {}
    screen_w = screen_h = None
    for f in sorted(args.data_dir.glob("benchmark_*_2026-06-15-*.csv")):
        m = re.search(r"benchmark_(facemesh|webgazer)_\w+_(\d+x\d+)_", f.name)
        if not m:
            continue
        eng, grid = m.groups()
        meta = parse_meta(f)
        pxdeg = float(meta.get("px_per_degree", "45"))
        runs.setdefault((eng, grid), []).append({
            "err_deg": to_deg(float(meta["mean_error_px"]), pxdeg),
            "hit_pct": float(meta.get("hit_rate_pct", "nan")),
            "inf_ms": float(meta.get("inference_latency_median_ms", "nan")),
        })
        screen_w = float(meta["screen_width"])
        screen_h = float(meta["screen_height"])
    if screen_w is None:
        print("error: no grid CSVs found", file=sys.stderr)
        return 1

    # Nominal pxdeg for the pitch labels comes from any header; the exact
    # formula overrides it when --px-per-cm is set.
    pitches = []
    for g in LEVELS:
        cols, rows = (int(x) for x in g.split("x"))
        pitch_px = math.sqrt(screen_w * screen_h / (cols * rows))
        pitches.append(to_deg(pitch_px, 45.0))

    def series(eng: str, key: str) -> tuple[list[float], list[float]]:
        means, sds = [], []
        for g in LEVELS:
            vals = [r[key] for r in runs[(eng, g)]]
            means.append(st.mean(vals))
            sds.append(st.stdev(vals) if len(vals) > 1 else 0.0)
        return means, sds

    # ---- Pursuit 8x16 reference pair (§4) ------------------------------
    refs = {}
    for eng, f in (("facemesh", args.ref_fm), ("webgazer", args.ref_wg)):
        meta = parse_meta(f)
        pxdeg = float(meta.get("px_per_degree", "45"))
        refs[eng] = {
            "err_deg": to_deg(float(meta["mean_error_px"]), pxdeg),
            "inf_ms": float(meta["inference_latency_median_ms"]),
        }

    plt.rcParams.update({"font.family": "serif", "font.size": 13})

    def setup_axes(ax):
        ax.set_xscale("log")
        ax.set_xlim(pitches[0] * 1.35, pitches[-1] * 0.62)
        ax.set_xticks(pitches)
        ax.set_xticklabels([f"{v:.1f}" for v in pitches], fontsize=13)
        ax.minorticks_off()
        ax.set_xlabel(r"Cell pitch ($^\circ$ visual angle) — denser grids left")
        ax.grid(True, axis="y", color="#dddddd", lw=0.6, ls=":")
        top = ax.secondary_xaxis("top")
        top.set_xticks(pitches)
        top.set_xticklabels([f"L{i+1}" for i in range(len(LEVELS))], fontsize=14)
        top.minorticks_off()

    ref_x = pitches[-1] * 0.72  # diamonds sit just right of L6

    # ---- Figure 1: mean angular error vs pitch -------------------------
    fig, ax = plt.subplots(figsize=(7.4, 5.2))
    setup_axes(ax)
    for eng, color, marker, label in (
        ("facemesh", FM_COLOR, "o", "FaceMesh (pursuit)"),
        ("webgazer", WG_COLOR, "s", "WebGazer (9point)"),
    ):
        means, sds = series(eng, "err_deg")
        ax.errorbar(pitches, means, yerr=sds, color=color, marker=marker,
                    markersize=7, lw=2, capsize=4, label=label, zorder=3)
        ax.plot(ref_x, refs[eng]["err_deg"], marker="D", markersize=11,
                markerfacecolor="none", markeredgecolor=color,
                markeredgewidth=1.8, clip_on=False, zorder=4)
    if args.band_deg:
        ax.axhspan(0, args.band_deg, color="#e6e6e6", zorder=0)
        ax.text(0.015, args.band_deg * 0.28,
                f"{args.band_deg:g}$^\\circ$ between-run variability band",
                transform=ax.get_yaxis_transform(), color="#888888",
                fontsize=12)
    ax.plot([], [], marker="D", markersize=10, markerfacecolor="none",
            markeredgecolor="#777777", lw=0,
            label=r"8$\times$16, pursuit ($N=1$, §4)")
    ax.set_ylabel(r"Mean angular error ($^\circ$)")
    ax.set_ylim(0, 13)
    ax.legend(loc="upper center", fontsize=11, frameon=False, ncol=2)
    fig.tight_layout()
    fig.savefig(args.out_dir / "grid_curve.png", dpi=140, bbox_inches="tight")
    plt.close(fig)

    # ---- Figure 2: per-cell hit rate vs pitch ---------------------------
    fig, ax = plt.subplots(figsize=(7.4, 5.2))
    setup_axes(ax)
    for eng, color, marker, label in (
        ("facemesh", FM_COLOR, "o", "FaceMesh (pursuit)"),
        ("webgazer", WG_COLOR, "s", "WebGazer (9point)"),
    ):
        means, sds = series(eng, "hit_pct")
        ax.errorbar(pitches, means, yerr=sds, color=color, marker=marker,
                    markersize=7, lw=2, capsize=4, label=label, zorder=3)
    ax.set_ylabel("Per-cell hit rate (%)")
    ax.set_ylim(0, 108)
    ax.legend(loc="upper right", fontsize=11, frameon=False)
    fig.tight_layout()
    fig.savefig(args.out_dir / "grid_class.png", dpi=140, bbox_inches="tight")
    plt.close(fig)

    # ---- Figure 3: median inference latency vs pitch --------------------
    fig, ax = plt.subplots(figsize=(7.4, 5.2))
    setup_axes(ax)
    for eng, color, marker, label in (
        ("facemesh", FM_COLOR, "o", "FaceMesh (pursuit)"),
        ("webgazer", WG_COLOR, "s", "WebGazer (9point)"),
    ):
        meds, los, his = [], [], []
        excl_x, excl_y = [], []
        for g, pitch in zip(LEVELS, pitches):
            vals = [r["inf_ms"] for r in runs[(eng, g)]]
            if eng == "webgazer" and g == "4x8":
                excl = [v for v in vals if round(v) in {round(c) for c in CONTENTION_MS}]
                vals = [v for v in vals if round(v) not in {round(c) for c in CONTENTION_MS}]
                excl_x += [pitch] * len(excl)
                excl_y += excl
            med = st.median(vals)
            meds.append(med)
            los.append(med - min(vals))
            his.append(max(vals) - med)
        ax.errorbar(pitches, meds, yerr=[los, his], color=color, marker=marker,
                    markersize=7, lw=2, capsize=4, label=label, zorder=3)
        if excl_x:
            ax.plot(excl_x, excl_y, marker="x", markersize=9, lw=0,
                    color=color, alpha=0.45, markeredgewidth=1.6, zorder=2)
            ax.annotate("host-CPU contention\n(2 WebGazer L4 runs, excluded)",
                        xy=(excl_x[0], max(excl_y)),
                        xytext=(pitches[1], max(excl_y) + 3),
                        color="#888888", fontsize=11,
                        arrowprops=dict(arrowstyle="-", color="#aaaaaa", lw=0.8))
        ax.plot(ref_x, refs[eng]["inf_ms"], marker="D", markersize=11,
                markerfacecolor="none", markeredgecolor=color,
                markeredgewidth=1.8, clip_on=False, zorder=4)
    ax.plot([], [], marker="D", markersize=10, markerfacecolor="none",
            markeredgecolor="#777777", lw=0,
            label=r"8$\times$16, pursuit ($N=1$, §4)")
    ax.set_ylabel("Median inference latency (ms)")
    ax.set_ylim(0, 70)
    ax.legend(loc="lower left", fontsize=11, frameon=False)
    fig.tight_layout()
    fig.savefig(args.out_dir / "grid_latency.png", dpi=140, bbox_inches="tight")
    plt.close(fig)

    for name in ("grid_curve.png", "grid_class.png", "grid_latency.png"):
        print(f"wrote {args.out_dir / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
