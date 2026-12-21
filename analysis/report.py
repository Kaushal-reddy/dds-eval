"""Write the evaluation report from the test and sweep results.

Usage: python -m analysis.report [--output-dir DIR] [--name NAME]

Run the functional tests (tb/run_tests.py) and the sweep (analysis.sweep) first.
All measured values in the report come from their result files.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import subprocess
import sys
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.plots import (
    plot_sfdr_against_p,
    plot_snr_against_d,
    plot_spectrum,
    plot_time_domain,
)
from analysis.sweep import OUTPUT_DIR as SWEEP_DIR
from analysis.sweep import SWEEP_CONFIG_PATH
from model.dut_config import DUT_CONFIG_PATH, REPO_ROOT, DutConfig, load_dut_config

sys.path.insert(0, str(REPO_ROOT / "tb"))
from run_tests import BUILD_ROOT, TB_DIR, read_results  # noqa: E402

DOCS_DIR = REPO_ROOT / "docs"
FUNCTIONAL_RESULTS = BUILD_ROOT / "test_functional" / "results.xml"
METRICS_FILE = SWEEP_DIR / "metrics.csv"

CASE_TITLES = {
    "coherent_no_truncation": "coherent, no phase truncation",
    "coherent_with_truncation": "coherent, with phase truncation",
    "noncoherent_windowed": "non-coherent, windowed, with phase truncation",
}

log = logging.getLogger(__name__)


def check_up_to_date(result: Path, inputs: Iterable[Path], command: str) -> None:
    """Raise if a result file is missing or older than something it depends on."""
    if not result.is_file():
        raise RuntimeError(f"{result} not found, run: {command}")
    for source in inputs:
        if source.stat().st_mtime > result.stat().st_mtime:
            raise RuntimeError(f"{result.name} is older than {source.name}, run: {command}")


def markdown_table(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """Return a Markdown table."""
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def functional_rows(plan_text: str, results: dict[str, str]) -> list[tuple[str, str, str, str]]:
    """Return (ID, test, purpose, result) for every test in the test plan.

    The result comes from the simulation, not from the plan. A test that is in only
    one of the two is an error.
    """
    planned = re.findall(r"^\| (FT-\d+) \| `(\w+)` \| (.+?) \| .+? \|$", plan_text, re.MULTILINE)
    statuses = {name.rsplit(".", 1)[-1]: status for name, status in results.items()}
    if {name for _, name, _ in planned} != set(statuses):
        raise RuntimeError("the test plan and the simulation results list different tests")
    return [(test_id, f"`{name}`", purpose, statuses[name]) for test_id, name, purpose in planned]


def issue_rows(issues_text: str) -> list[tuple[str, str, str]]:
    """Return (ID, title, status) for every entry in docs/issues.md."""
    pattern = r"^## (OBS-\d+): (.+?)\n\n- \*\*Status:\*\* (.+?)$"
    rows = re.findall(pattern, issues_text, re.MULTILINE)
    if len(rows) != len(re.findall(r"^## ", issues_text, re.MULTILINE)):
        raise RuntimeError("could not read every entry in issues.md")
    return rows


def git_description() -> str:
    """Return the commit of this repo, marked if there are uncommitted changes."""
    command = ["git", "-C", str(REPO_ROOT), "describe", "--always", "--dirty", "--abbrev=8"]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()


def make_plots(metrics: pd.DataFrame, config: DutConfig, plot_dir: Path) -> dict[str, Path]:
    """Write all plots and return their files by name."""
    plot_dir.mkdir(parents=True, exist_ok=True)
    files = {name: plot_dir / f"{name}.png" for name in ["time_domain", "sfdr_vs_p", "snr_vs_d"]}
    default = metrics[(metrics["p_phase"] == config.p_phase) & (metrics["d_out"] == config.d_out)]
    for row in default.itertuples():
        samples = np.load(REPO_ROOT / row.samples_file)
        files[row.case] = plot_dir / f"spectrum_{row.case}.png"
        title = CASE_TITLES[row.case]
        plot_spectrum(samples, row, f"Spectrum: {title}", files[row.case])
        if row.case == "coherent_with_truncation":
            plot_time_domain(samples, row.ftw, config, files["time_domain"])
    plot_sfdr_against_p(metrics, files["sfdr_vs_p"])
    plot_snr_against_d(metrics, files["snr_vs_d"])
    return files


def metrics_table(metrics: pd.DataFrame) -> str:
    """Return the characterisation results as a Markdown table."""
    header = ["P", "D", "FTW", "SFDR (dBc)", "Truncation theory (dBc)", "SNR (dB)"]
    header += ["Quantisation theory (dB)", "SINAD (dB)", "ENOB (bits)"]
    rows = []
    for row in metrics.sort_values(["p_phase", "d_out"]).itertuples():
        theory = row.theory_truncation_sfdr_dbc
        rows.append(
            [row.p_phase, row.d_out, row.ftw, f"{row.sfdr_dbc:.1f}"]
            + ["none" if np.isinf(theory) else f"{theory:.1f}", f"{row.snr_db:.1f}"]
            + [f"{row.theory_quantisation_snr_db:.1f}", f"{row.sinad_db:.1f}"]
            + [f"{row.enob_bits:.1f}"]
        )
    return markdown_table(header, rows)


def discussion(metrics: pd.DataFrame, config: DutConfig) -> str:
    """Return the comparison with theory, with all numbers taken from the metrics."""
    table = metrics.set_index(["case", "p_phase", "d_out"])
    clean = table.loc["coherent_no_truncation"]
    truncated = table.loc["coherent_with_truncation"]
    windowed = table.loc["noncoherent_windowed"]
    p_min, p_max = metrics["p_phase"].min(), metrics["p_phase"].max()
    d_min, d_max = metrics["d_out"].min(), metrics["d_out"].max()

    wide = truncated.xs(d_max, level="d_out")
    sfdr_error = (wide["sfdr_dbc"] - wide["theory_truncation_sfdr_dbc"]).abs().max()
    p_values = wide.index.to_numpy()
    snr_error = np.abs(wide["snr_db"] - (6.02 * p_values - 5.17)).max()
    coarse = truncated.loc[(p_max, d_min)]
    clean_error = clean["snr_db"] - clean["theory_quantisation_snr_db"]
    large_tables = clean_error[clean_error.index.get_level_values("p_phase") > p_min].abs().max()
    small_table = clean_error.loc[p_min]
    method_error = (windowed["sfdr_dbc"] - truncated["sfdr_dbc"]).abs()
    original = truncated.loc[(config.p_phase, config.d_out)]
    original_wide = truncated.loc[(config.p_phase, d_max)]
    larger = truncated.loc[(10, config.d_out)]
    frequency_error_hz = metrics["frequency_error_hz"].abs().max()

    return f"""### Where the results match theory

- **Phase truncation sets SFDR.** At D = {d_max}, SFDR is within {max(sfdr_error, 0.01):.2f} dB of the
  truncation theory at every P. The rule of 6.02 × P is a close approximation of it.
- **Phase truncation also sets SNR.** A uniform phase error gives an SNR of 6.02 × P - 5.17 dB. At
  D = {d_max} the results are within {max(snr_error, 0.01):.2f} dB of this.
- **Without truncation, output width sets SNR.** For P above {p_min}, SNR is within
  {large_tables:.1f} dB of 6.02 × D + 1.76.
- **Frequency is exact.** The largest measured error is {frequency_error_hz:.1f} Hz, in a windowed
  record. It comes from the measurement, because the samples equal the model.

### Where the results differ, and why

- **Coarse output with a large table.** At P = {p_max} and D = {d_min}, SFDR is
  {coarse.sfdr_dbc:.1f} dBc, below the truncation theory of {coarse.theory_truncation_sfdr_dbc:.1f} dBc.
  The spurs from rounding to {d_min} bits are then larger than the truncation spurs.
- **Small table without truncation.** At P = {p_min}, SNR is up to {small_table.max():.1f} dB above
  6.02 × D + 1.76. The theory assumes random rounding errors. A table of {1 << p_min} entries has only
  {1 << p_min} fixed errors, which repeat every cycle, so the result depends on those entries.
- **Coherent and windowed results.** SFDR from the two methods agrees within
  {method_error.xs(d_max, level="d_out").max():.2f} dB at D = {d_max}, but differs by up to
  {method_error.max():.1f} dB elsewhere. The windowed record is 8 times shorter, and spurs closer
  than the main lobe of the window are measured as one. This matters when many small rounding
  spurs lie close together.
- **Table peak below full scale.** The peak is {config.headroom_codes} codes below 2^(D-1), so the
  fundamental is at {original.fundamental_dbfs:.2f} dBFS at D = {config.d_out}. The loss shrinks as D
  grows.

The core has a full-cycle table, so quarter-wave symmetry has no effect here.

### What this means for the original design

With P = {config.p_phase} and D = {config.d_out}, SFDR is {original.sfdr_dbc:.1f} dBc and ENOB is
{original.enob_bits:.1f} bits with phase truncation. This applies to every FTW that is not a multiple
of 2^(N-P) = {1 << (config.n_acc - config.p_phase)}. The table is the limit:

- Widening only the output to {d_max} bits leaves SFDR at {original_wide.sfdr_dbc:.1f} dBc.
- Enlarging only the table to 1024 entries (P = 10) gives {larger.sfdr_dbc:.1f} dBc and
  {larger.enob_bits:.1f} bits.
"""


def build_report(output_dir: Path, name: str) -> Path:
    """Write the report and its plots, and return the report file."""
    config = load_dut_config()
    rtl = [REPO_ROOT / source for source in config.sources]
    check_up_to_date(
        FUNCTIONAL_RESULTS,
        [*rtl, DUT_CONFIG_PATH, TB_DIR / "test_functional.py"],
        "python tb/run_tests.py",
    )
    check_up_to_date(
        METRICS_FILE, [*rtl, DUT_CONFIG_PATH, SWEEP_CONFIG_PATH], "python -m analysis.sweep"
    )
    metrics = pd.read_csv(METRICS_FILE)
    tests = functional_rows(
        (DOCS_DIR / "test_plan.md").read_text("utf-8"), read_results(FUNCTIONAL_RESULTS)
    )
    issues = issue_rows((DOCS_DIR / "issues.md").read_text("utf-8"))

    output_dir.mkdir(parents=True, exist_ok=True)
    plots = make_plots(metrics, config, output_dir / f"{name}_plots")
    images = {key: file.relative_to(output_dir).as_posix() for key, file in plots.items()}
    docs = Path(os.path.relpath(DOCS_DIR, output_dir)).as_posix()
    counts = {status: sum(row[3] == status for row in tests) for status in ("PASS", "FAIL", "SKIP")}
    f_clk_mhz = config.f_clk_hz / 1e6

    spectra = "\n\n".join(
        f"![Spectrum, {title}]({images[case]})" for case, title in CASE_TITLES.items()
    )
    sweeps = "\n\n".join(
        f"### {title[0].upper()}{title[1:]}\n\n{metrics_table(metrics[metrics['case'] == case])}"
        for case, title in CASE_TITLES.items()
    )
    text = f"""# DDS core evaluation report

**All results are from RTL simulation (Icarus Verilog and cocotb). Nothing was measured on
hardware.**

- Generated: {datetime.now():%Y-%m-%d %H:%M}
- Repo version: `{git_description()}`
- Design: `{config.toplevel}`, accumulator N = {config.n_acc}, table address P = {config.p_phase},
  output D = {config.d_out} bits, clock {f_clk_mhz:g} MHz
- Frequency resolution: {config.f_clk_hz / (1 << config.n_acc):.1f} Hz

## Functional tests

{counts["PASS"]} passed, {counts["FAIL"]} failed, {counts["SKIP"]} skipped. Stimulus and pass
criteria are in the [test plan]({docs}/test_plan.md).

{markdown_table(["ID", "Test", "Purpose", "Result"], tests)}

Skipped tests need inputs that the core does not have.

## Output waveform

![RTL and model output]({images["time_domain"]})

## Spectra of the original design

P = {config.p_phase}, D = {config.d_out}. The noise floor of the first plot is below the plotted range,
because the output repeats every {1 << config.p_phase} samples and has energy only at its harmonics.
Long records are drawn as the largest level in each group of neighbouring bins.

{spectra}

## Effect of table size and output width

![SFDR against P]({images["sfdr_vs_p"]})

![SNR against D]({images["snr_vs_d"]})

## Discussion

{discussion(metrics, config)}
## Characterisation results

{len(metrics)} captures. Every sample of every capture equals the golden model. "None" means that phase
truncation adds no spurs in that case.

{sweeps}

## Issues found

{markdown_table(["ID", "Issue", "Status"], issues)}

Details are in [issues.md]({docs}/issues.md). Changes to the RTL are in
[rtl_changes.md]({docs}/rtl_changes.md).

## Next steps

- Measure on hardware: KV260 with a DAC, and a scope or spectrum analyser. The DAC and clock
  jitter will add spurs and noise that are not in these results.
- Phase dithering, to turn truncation spurs into noise.
- Phase-to-amplitude compression, such as a quarter-wave table, to get a larger P in the same
  memory.
- Taylor-series correction, to use the truncated phase bits without a larger table.
"""
    report_file = output_dir / f"{name}.md"
    report_file.write_text(text, encoding="utf-8")
    return report_file


def main() -> None:
    """Write a report into results/, or where the arguments say."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "results")
    parser.add_argument("--name", default=f"report_{datetime.now():%Y%m%d_%H%M%S}")
    args = parser.parse_args()
    log.info("Report written to %s", build_report(args.output_dir.resolve(), args.name))


if __name__ == "__main__":
    main()
