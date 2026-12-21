"""Build the core with Icarus Verilog and run cocotb test modules.

Usage: python tb/run_tests.py [module ...] [--waves]
With no module names, DEFAULT_MODULES are run.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from xml.etree import ElementTree

from cocotb_tools.runner import get_runner

TB_DIR = Path(__file__).resolve().parent
# The simulator process inherits this path, so tests can import tb/ and model/.
sys.path[:0] = [str(TB_DIR), str(TB_DIR.parent)]

from model.dut_config import REPO_ROOT, load_dut_config  # noqa: E402

BUILD_ROOT = TB_DIR / "sim_build"
DEFAULT_MODULES = ("test_smoke", "test_functional", "test_equivalence")

# Modules that need more than the core itself: (top level, extra sources)
TEST_BENCHES = {
    "test_equivalence": (
        "equivalence_top",
        [TB_DIR / "equivalence_top.v", TB_DIR / "reference" / "nco_original.v"],
    ),
}

log = logging.getLogger("run_tests")


def read_results(results_file: Path) -> dict[str, str]:
    """Return {test name: "PASS", "FAIL" or "SKIP"} from a cocotb results file."""
    if not results_file.is_file():
        raise RuntimeError(f"simulation ended without writing {results_file}")
    results = {}
    for case in ElementTree.parse(results_file).getroot().iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            status = "FAIL"
        elif case.find("skipped") is not None:
            status = "SKIP"
        else:
            status = "PASS"
        results[str(case.get("name"))] = status
    return results


def run_module(
    module: str,
    waves: bool = False,
    sources: Sequence[Path] | None = None,
    build_dir: Path | None = None,
    log_file: Path | None = None,
    parameters: Mapping[str, int] | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Build and run one test module and return the status of each test.

    sources replaces the RTL files from the configuration. log_file takes the
    simulator output instead of the console. parameters overrides those of the
    top level, and env is passed to the test.
    """
    config = load_dut_config()
    sources = sources or [REPO_ROOT / source for source in config.sources]
    toplevel, extra_sources = TEST_BENCHES.get(module, (config.toplevel, []))
    build_dir = build_dir or BUILD_ROOT / module
    results_file = build_dir / "results.xml"
    results_file.unlink(missing_ok=True)  # never report an old result
    runner = get_runner("icarus")
    runner.build(
        sources=[*sources, *extra_sources],
        hdl_toplevel=toplevel,
        parameters=parameters or {},
        build_dir=build_dir,
        build_args=["-Wall"],
        timescale=("1ns", "1ps"),
        waves=waves,
        always=True,
    )
    runner.test(
        hdl_toplevel=toplevel,
        test_module=module,
        build_dir=build_dir,
        test_dir=TB_DIR,
        results_xml=str(results_file),
        waves=waves,
        log_file=log_file,
        extra_env=env or {},
    )
    return read_results(results_file)


def main() -> int:
    """Run the requested modules. Returns 0 only if tests ran and none failed."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules", nargs="*", help="test modules, e.g. test_smoke")
    parser.add_argument("--waves", action="store_true", help="save waveforms")
    args = parser.parse_args()

    modules = args.modules or DEFAULT_MODULES
    statuses: list[str] = []
    for module in modules:
        statuses += run_module(module, args.waves).values()
    counts = {status: statuses.count(status) for status in ("PASS", "FAIL", "SKIP")}
    log.info("All modules: %s", ", ".join(f"{n} {status}" for status, n in counts.items()))
    return 0 if counts["PASS"] > 0 and counts["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
