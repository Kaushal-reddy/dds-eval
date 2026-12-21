"""Check that the functional tests detect known faults.

Each fault is put into a temporary copy of the RTL under tb/sim_build/faults/.
The files in rtl/ are only read. The faults and the tests that must catch them
are listed in docs/test_plan.md.

Usage: python tb/fault_injection.py
"""

from __future__ import annotations

import logging
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

from run_tests import BUILD_ROOT, run_module

from model.dut_config import REPO_ROOT, load_dut_config

TEST_MODULE = "test_functional"
MAX_WORKERS = 5

log = logging.getLogger("fault_injection")


@dataclass(frozen=True)
class Fault:
    """A change to the RTL source and the tests that must fail because of it."""

    name: str
    replacements: tuple[tuple[str, str], ...]
    must_fail: frozenset[str]


ACCUMULATE = "phase <= phase + tuning_word;"

FAULTS = (
    Fault(
        "accumulator_adds_ftw_plus_1",
        ((ACCUMULATE, "phase <= phase + tuning_word + 1;"),),
        frozenset({"test_matches_model", "test_ftw_zero", "test_ftw_change_on_the_fly"}),
    ),
    Fault(
        "table_entry_wrong_by_1_lsb",
        (("integer k;", "integer k;\n    initial #0 sine_table[4] = sine_table[4] + 1;"),),
        frozenset({"test_matches_model", "test_max_ftw"}),
    ),
    Fault(
        "accumulator_one_bit_too_narrow",
        ((ACCUMULATE, "phase <= (phase + tuning_word) & 16'h7FFF;"),),
        frozenset({"test_output_frequency", "test_nyquist", "test_max_ftw"}),
    ),
    Fault(
        "phase_reset_removed",
        (
            (
                "always @(posedge clk or posedge rst) begin",
                "initial phase = 0;\n    always @(posedge clk) begin",
            ),
            ("if (rst) begin", "if (1'b0) begin"),
        ),
        frozenset({"test_reset", "test_reset_mid_run"}),
    ),
    Fault(
        "extra_output_register",
        (
            (
                "sinewave_output <= lookup_table_out;",
                "extra <= lookup_table_out;\n        sinewave_output <= extra;",
            ),
            ("wire [P-1:0] phase_idx;", "wire [P-1:0] phase_idx;\n    reg  [D-1:0] extra;"),
        ),
        frozenset({"test_matches_model", "test_ftw_change_on_the_fly"}),
    ),
)


def run_with_fault(fault: Fault) -> dict[str, str]:
    """Run the functional tests on a copy of the RTL that contains the fault."""
    (source,) = load_dut_config().sources
    text = (REPO_ROOT / source).read_text(encoding="utf-8")
    for old, new in fault.replacements:
        if text.count(old) != 1:
            raise ValueError(f"{fault.name}: expected one match for {old!r}")
        text = text.replace(old, new)
    build_dir = BUILD_ROOT / "faults" / fault.name
    build_dir.mkdir(parents=True, exist_ok=True)
    faulty_source = build_dir / "faulty_rtl.v"
    faulty_source.write_text(text, encoding="utf-8")
    return run_module(
        TEST_MODULE,
        sources=[faulty_source],
        build_dir=build_dir,
        log_file=build_dir / "simulation.log",
    )


def main() -> int:
    """Run every fault. Returns 0 only if all required tests failed."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    all_caught = True
    with ProcessPoolExecutor(MAX_WORKERS) as pool:
        for fault, results in zip(FAULTS, pool.map(run_with_fault, FAULTS)):
            failed = {name.rsplit(".", 1)[-1] for name, s in results.items() if s == "FAIL"}
            missed = fault.must_fail - failed
            all_caught &= not missed
            log.info("%s: %s", fault.name, "MISSED by a required test" if missed else "caught")
            log.info("    failed tests: %s", ", ".join(sorted(failed)) or "none")
            if missed:
                log.error("    should also have failed: %s", ", ".join(sorted(missed)))
    return 0 if all_caught else 1


if __name__ == "__main__":
    sys.exit(main())
