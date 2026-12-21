"""Build the core with Icarus Verilog and run cocotb test modules.

Usage: python tb/run_tests.py [module ...] [--waves]
With no module names, every tb/test_*.py module is run.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from cocotb_tools.runner import get_results, get_runner

TB_DIR = Path(__file__).resolve().parent
# The simulator process inherits this path, so tests can import tb/ and model/.
sys.path[:0] = [str(TB_DIR), str(TB_DIR.parent)]

from model.dut_config import REPO_ROOT, load_dut_config  # noqa: E402

log = logging.getLogger("run_tests")


def run_module(module: str, waves: bool = False) -> tuple[int, int]:
    """Build and run one test module. Returns (tests run, tests failed)."""
    config = load_dut_config()
    build_dir = TB_DIR / "sim_build" / module
    runner = get_runner("icarus")
    runner.build(
        sources=[REPO_ROOT / source for source in config.sources],
        hdl_toplevel=config.toplevel,
        build_dir=build_dir,
        build_args=["-Wall"],
        timescale=("1ns", "1ps"),
        waves=waves,
        always=True,
    )
    results_file = runner.test(
        hdl_toplevel=config.toplevel,
        test_module=module,
        build_dir=build_dir,
        test_dir=TB_DIR,
        results_xml=str(build_dir / "results.xml"),
        waves=waves,
    )
    return get_results(results_file)


def main() -> int:
    """Run the requested modules. Returns 0 only if tests ran and all passed."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("modules", nargs="*", help="test modules, e.g. test_smoke")
    parser.add_argument("--waves", action="store_true", help="save waveforms")
    args = parser.parse_args()

    modules = args.modules or sorted(path.stem for path in TB_DIR.glob("test_*.py"))
    total = failed = 0
    for module in modules:
        module_total, module_failed = run_module(module, args.waves)
        log.info("%s: %d run, %d failed", module, module_total, module_failed)
        total += module_total
        failed += module_failed
    log.info("Total: %d run, %d failed", total, failed)
    return 0 if total > 0 and failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
