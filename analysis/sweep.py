"""Run the characterisation sweep on the RTL and collect the metrics.

Usage: python -m analysis.sweep

Reads configs/sweep.yaml and writes results/sweep/samples/*.npy and
results/sweep/metrics.csv. Every capture is also compared with the golden model.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from analysis.spectrum import analyse
from model.dut_config import REPO_ROOT, DutConfig, load_dut_config

sys.path.insert(0, str(REPO_ROOT / "tb"))
from run_tests import BUILD_ROOT, run_module  # noqa: E402

SWEEP_CONFIG_PATH = REPO_ROOT / "configs" / "sweep.yaml"
OUTPUT_DIR = REPO_ROOT / "results" / "sweep"
MAX_WORKERS = min(10, max(1, (os.cpu_count() or 2) // 2))

log = logging.getLogger(__name__)


def untruncated_ftw(f_target_hz: float, config: DutConfig) -> int:
    """Return the odd multiple of 2^(N-P) nearest to f_target_hz, below Nyquist."""
    step = 1 << (config.n_acc - config.p_phase)
    target = f_target_hz / config.f_clk_hz * (1 << config.n_acc) / step
    odd_multiples = range(1, 1 << (config.p_phase - 1), 2)
    return step * min(odd_multiples, key=lambda multiple: abs(multiple - target))


def resolve_ftw(case: dict[str, Any], config: DutConfig) -> int:
    """Return the FTW of a case, and reject an unwindowed non-coherent record."""
    ftw = case["ftw"] if "ftw" in case else untruncated_ftw(case["f_target_hz"], config)
    if case["window"] is None and ftw * case["n_samples"] % (1 << config.n_acc):
        raise ValueError(f"{case['name']}: FTW {ftw} is not coherent, use a window")
    return ftw


def truncation_sfdr_dbc(ftw: int, config: DutConfig) -> float:
    """Return the SFDR set by phase truncation alone, for an ideal table.

    Infinite if the truncated bits of FTW are zero. Otherwise the phase error
    repeats every 2^(N-P) / gcd clocks and the largest spur follows from the
    ratio of two sines. It approaches 6.02 * P for long repeats.
    """
    step = 1 << (config.n_acc - config.p_phase)
    if ftw % step == 0:
        return float("inf")
    repeat = step // np.gcd(ftw, step)
    entries = 1 << config.p_phase
    # Images of the tone sit at 1 + m * 2^P. m = -1 is the largest.
    grid = entries * repeat
    fundamental = 1 / np.sin(np.pi / grid)
    spur = 1 / np.sin(np.pi * (entries - 1) / grid)
    return float(20 * np.log10(fundamental / spur))


def run_configuration(config: DutConfig, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Capture and analyse all FTW cases for one pair of P and D."""
    name = f"p{config.p_phase:02d}_d{config.d_out:02d}"
    build_dir = BUILD_ROOT / "sweep" / name
    build_dir.mkdir(parents=True, exist_ok=True)
    captures = [
        {
            "ftw": resolve_ftw(case, config),
            "n_samples": case["n_samples"],
            "file": str(OUTPUT_DIR / "samples" / f"{name}_{case['name']}.npy"),
        }
        for case in cases
    ]
    job_file = build_dir / "job.json"
    job_file.write_text(json.dumps({"config": asdict(config), "captures": captures}), "utf-8")
    log_file = build_dir / "simulation.log"
    results = run_module(
        "test_characterise",
        build_dir=build_dir,
        log_file=log_file,
        parameters={"N": config.n_acc, "P": config.p_phase, "D": config.d_out},
        env={"DDS_SWEEP_JOB": str(job_file)},
    )
    if list(results.values()) != ["PASS"]:
        raise RuntimeError(f"{name}: capture failed, see {log_file}")
    return [
        measure(config, case, capture["ftw"], Path(capture["file"]))
        for case, capture in zip(cases, captures)
    ]


def measure(config: DutConfig, case: dict[str, Any], ftw: int, file: Path) -> dict[str, Any]:
    """Analyse one capture and return its row of the metrics table."""
    metrics = analyse(np.load(file), config.f_clk_hz, config.d_out, case["window"])
    metrics["top_spurs"] = json.dumps(metrics["top_spurs"])
    expected_hz = ftw * config.f_clk_hz / (1 << config.n_acc)
    return {
        "case": case["name"],
        "p_phase": config.p_phase,
        "d_out": config.d_out,
        "n_acc": config.n_acc,
        "f_clk_hz": config.f_clk_hz,
        "ftw": ftw,
        "n_samples": case["n_samples"],
        "window": case["window"] or "none",
        "expected_hz": expected_hz,
        "frequency_error_hz": metrics["fundamental_hz"] - expected_hz,
        **metrics,
        "theory_truncation_sfdr_dbc": truncation_sfdr_dbc(ftw, config),
        "theory_quantisation_snr_db": 6.02 * config.d_out + 1.76,
        "samples_file": file.relative_to(REPO_ROOT).as_posix(),
    }


def main() -> None:
    """Run the whole sweep and write the metrics file."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sweep = yaml.safe_load(SWEEP_CONFIG_PATH.read_text(encoding="utf-8"))
    (OUTPUT_DIR / "samples").mkdir(parents=True, exist_ok=True)
    configs = [
        replace(load_dut_config(), p_phase=p_phase, d_out=d_out)
        for p_phase, d_out in product(sweep["p_phase_values"], sweep["d_out_values"])
    ]
    cases = sweep["ftw_cases"]
    with ProcessPoolExecutor(MAX_WORKERS) as pool:
        rows = pool.map(run_configuration, configs, [cases] * len(configs))
        table = pd.DataFrame([row for group in rows for row in group])
    table = table.sort_values(["case", "p_phase", "d_out"])
    table.to_csv(OUTPUT_DIR / "metrics.csv", index=False)
    log.info("%d captures, all equal to the golden model", len(table))
    log.info("Metrics written to %s", OUTPUT_DIR / "metrics.csv")


if __name__ == "__main__":
    main()
