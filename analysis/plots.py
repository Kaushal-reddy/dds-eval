"""Plots for the evaluation report. Each function writes one PNG file."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from analysis.spectrum import make_window, power_spectrum  # noqa: E402
from model.dds_model import DDSModel  # noqa: E402
from model.dut_config import DutConfig  # noqa: E402

SERIES_COLOURS = ("#257de0", "#f47230", "#00b894")
INK = "#191919"
SECONDARY_INK = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SPECTRUM_FLOOR_DBFS = -120
MAX_SPECTRUM_POINTS = 1024  # one group then covers the spur spacing of a 2^16 record

plt.rcParams.update(
    {
        "font.family": ["Segoe UI", "DejaVu Sans"],
        "font.size": 12,
        "axes.edgecolor": AXIS,
        "axes.labelcolor": SECONDARY_INK,
        "axes.titlesize": 13,
        "axes.titlelocation": "left",
        "axes.titlecolor": INK,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": SECONDARY_INK,
        "ytick.color": SECONDARY_INK,
        "text.color": INK,
        "grid.color": GRID,
        "legend.frameon": False,
        "lines.linewidth": 2,
        "savefig.dpi": 150,
    }
)

MARKER = {"marker": "o", "markersize": 9, "markeredgecolor": "white", "markeredgewidth": 1.5}
# Drawn over the measured lines, which would otherwise hide it, but under their markers
REFERENCE = {"color": INK, "linewidth": 1.5, "linestyle": (0, (6, 4)), "zorder": 2.5}


def _new_plot(title: str, x_label: str, y_label: str) -> tuple[Figure, Axes]:
    figure, axes = plt.subplots(figsize=(9, 4.8), layout="constrained")
    axes.set(title=title, xlabel=x_label, ylabel=y_label)
    axes.grid(axis="y", linewidth=0.8)
    return figure, axes


def _save(figure: Figure, file: Path) -> None:
    figure.savefig(file)
    plt.close(figure)


def plot_time_domain(
    samples: np.ndarray, ftw: int, config: DutConfig, file: Path, n_cycles: int = 3
) -> None:
    """Plot a few output cycles from the RTL with the golden model on top."""
    n_samples = int(np.ceil(n_cycles * (1 << config.n_acc) / ftw)) + 1
    time_us = np.arange(n_samples) / config.f_clk_hz * 1e6
    expected = DDSModel.from_config(config).run(ftw, n_samples)
    f_out_mhz = ftw * config.f_clk_hz / (1 << config.n_acc) / 1e6
    figure, axes = _new_plot(
        f"Output at {f_out_mhz:.3f} MHz (FTW {ftw}): RTL and golden model",
        "Time (µs)",
        "Output code",
    )
    axes.step(time_us, expected, where="post", color=SERIES_COLOURS[0], label="Golden model")
    axes.plot(
        time_us, samples[:n_samples], linestyle="none", color=SERIES_COLOURS[1], label="RTL", **MARKER
    )
    axes.set_ylim(-0.04 * (1 << config.d_out), 1.2 * (1 << config.d_out))
    axes.legend(loc="upper right", ncols=2)
    _save(figure, file)


def plot_spectrum(samples: np.ndarray, row: Any, title: str, file: Path) -> None:
    """Plot a spectrum in dBFS and mark the fundamental and the largest spur.

    The spectrum is scaled so that the peak of a tone reads its level, with or
    without a window. Long records are drawn as the largest level in each group
    of neighbouring bins.
    """
    window = None if row.window == "none" else row.window
    weights = make_window(window, len(samples))
    noise_bandwidth_bins = len(samples) * np.sum(weights**2) / np.sum(weights) ** 2
    full_scale_power = (1 << (row.d_out - 1)) ** 2 / 2
    power = power_spectrum(samples, window) * noise_bandwidth_bins / full_scale_power
    level_dbfs = 10 * np.log10(np.maximum(power, 1e-30))
    frequency_mhz = np.arange(len(power)) * row.f_clk_hz / len(samples) / 1e6

    figure, axes = _new_plot(title, "Frequency (MHz)", "Level (dBFS)")
    group = max(1, len(level_dbfs) // MAX_SPECTRUM_POINTS)
    n_groups = len(level_dbfs) // group
    grouped = level_dbfs[: n_groups * group].reshape(n_groups, group)
    largest = np.arange(n_groups) * group + grouped.argmax(axis=1)
    axes.plot(frequency_mhz[largest], level_dbfs[largest], color=SERIES_COLOURS[0], linewidth=0.8)
    marks = [
        (row.fundamental_bin, f"Fundamental\n{row.fundamental_hz / 1e6:.3f} MHz"),
        (
            round(row.largest_spur_hz * len(samples) / row.f_clk_hz),
            f"Largest spur\n−{row.sfdr_dbc:.1f} dBc",
        ),
    ]
    for (position, text), colour in zip(marks, (SERIES_COLOURS[0], SERIES_COLOURS[1])):
        axes.plot(frequency_mhz[position], level_dbfs[position], color=colour, zorder=3, **MARKER)
        axes.annotate(
            text,
            (frequency_mhz[position], level_dbfs[position]),
            xytext=(9, 4),
            textcoords="offset points",
            fontsize=11,
        )
    axes.set_xlim(0, row.f_clk_hz / 2e6)
    axes.set_ylim(SPECTRUM_FLOOR_DBFS, 20)
    _save(figure, file)


def plot_sfdr_against_p(metrics: pd.DataFrame, file: Path) -> None:
    """Plot SFDR with phase truncation against P, for the narrowest and widest output."""
    data = metrics[metrics["case"] == "coherent_with_truncation"]
    figure, axes = _new_plot(
        "SFDR against table size, with phase truncation",
        "Table address width P (bits)",
        "SFDR (dBc)",
    )
    p_values = np.array(sorted(data["p_phase"].unique()))
    p_line = np.array([p_values[0] - 0.5, p_values[-1] + 0.5])
    axes.plot(p_line, 6.02 * p_line, label="Theory: 6.02 × P", **REFERENCE)
    for d_out, colour in zip((data["d_out"].max(), data["d_out"].min()), SERIES_COLOURS):
        series = data[data["d_out"] == d_out].sort_values("p_phase")
        axes.plot(
            series["p_phase"], series["sfdr_dbc"], color=colour, label=f"D = {d_out} bits", **MARKER
        )
        _label_end(axes, series["p_phase"].iloc[-1], series["sfdr_dbc"].iloc[-1])
    axes.set_xticks(p_values)
    axes.set_ylim(0, 85)
    axes.legend(loc="upper left")
    _save(figure, file)


def plot_snr_against_d(metrics: pd.DataFrame, file: Path) -> None:
    """Plot SNR against D for the largest table and for the original table."""
    figure, axes = _new_plot("SNR against output width", "Output width D (bits)", "SNR (dB)")
    d_values = np.array(sorted(metrics["d_out"].unique()))
    d_line = np.array([d_values[0] - 0.5, d_values[-1] + 0.5])
    axes.plot(d_line, 6.02 * d_line + 1.76, label="Theory: 6.02 × D + 1.76", **REFERENCE)
    p_max, p_min = metrics["p_phase"].max(), metrics["p_phase"].min()
    choices = (
        (p_max, "coherent_no_truncation", f"P = {p_max}, no phase truncation"),
        (p_max, "coherent_with_truncation", f"P = {p_max}, with phase truncation"),
        (p_min, "coherent_with_truncation", f"P = {p_min}, with phase truncation"),
    )
    for (p_phase, case, label), colour in zip(choices, SERIES_COLOURS):
        series = metrics[(metrics["p_phase"] == p_phase) & (metrics["case"] == case)]
        series = series.sort_values("d_out")
        axes.plot(series["d_out"], series["snr_db"], color=colour, label=label, **MARKER)
        _label_end(axes, series["d_out"].iloc[-1], series["snr_db"].iloc[-1])
    axes.set_xticks(d_values)
    axes.set_ylim(0, 115)
    axes.legend(loc="upper left", ncols=2, fontsize=11)
    _save(figure, file)


def _label_end(axes: Axes, x: float, y: float) -> None:
    """Write the value beside the last point of a series."""
    axes.annotate(
        f"{y:.1f}", (x, y), xytext=(9, -5), textcoords="offset points", va="center", fontsize=11
    )
