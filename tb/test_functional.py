"""Functional tests of the DDS core. IDs refer to docs/test_plan.md."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import cocotb
import numpy as np
import yaml

from dds_driver import DDSDriver
from model.dds_model import DDSModel
from model.dut_config import REPO_ROOT, load_dut_config

CONFIG = load_dut_config()
STIMULUS = yaml.safe_load((REPO_ROOT / "configs" / "functional.yaml").read_text("utf-8"))

MODULUS = 1 << CONFIG.n_acc
NYQUIST_FTW = MODULUS // 2
QUARTER_CYCLE = MODULUS // 4
MIDSCALE = CONFIG.midscale_code
PEAK = CONFIG.midscale_code + CONFIG.amplitude_codes
TROUGH = CONFIG.midscale_code - CONFIG.amplitude_codes


def assert_equal(actual: Sequence[int], expected: Sequence[int], label: str) -> None:
    """Compare two sequences and report the first mismatch."""
    assert len(actual) == len(expected), f"{label}: {len(actual)} of {len(expected)} samples"
    for index, (got, want) in enumerate(zip(actual, expected)):
        assert got == want, f"{label}: first mismatch at sample {index}: got {got}, expected {want}"


@cocotb.test()
async def test_reset(dut: Any) -> None:
    """FT-01: reset clears the phase without a clock edge, and the output one edge later."""
    driver = DDSDriver(dut, CONFIG)
    await driver.start(STIMULUS["reset_ftw"])

    driver.set_reset(True)
    await driver.settle()
    assert driver.phase == 0, "phase reset is not asynchronous"

    cycles = STIMULUS["reset_hold_cycles"]
    held = await driver.capture_with_phase(cycles)
    assert held == [(MIDSCALE, 0)] * cycles, f"(output, phase) not held in reset: {held}"


@cocotb.skipif(True, reason="FT-02: the core has no register interface")
@cocotb.test()
async def test_register_access(dut: Any) -> None:
    """FT-02: not applicable, the core has no register interface."""


@cocotb.test()
async def test_matches_model(dut: Any) -> None:
    """FT-03: the output equals the golden model on every sample."""
    driver = DDSDriver(dut, CONFIG)
    n_samples = STIMULUS["model_samples"]
    await driver.start(0)
    for ftw in STIMULUS["model_ftws"]:
        driver.set_ftw(ftw)
        driver.set_reset(True)
        await driver.next_sample_point()
        driver.set_reset(False)
        actual = await driver.capture(n_samples)
        expected = DDSModel.from_config(CONFIG).run(ftw, n_samples)
        assert_equal(actual, expected.tolist(), f"FTW {ftw}")


@cocotb.test()
async def test_output_frequency(dut: Any) -> None:
    """FT-04: the FFT peak is within one bin of FTW * f_clk / 2^N."""
    driver = DDSDriver(dut, CONFIG)
    n_fft = STIMULUS["frequency_n_fft"]
    bin_hz = CONFIG.f_clk_hz / n_fft
    await driver.start_and_reset(0)
    for ftw in STIMULUS["frequency_ftws"]:
        driver.set_ftw(ftw)
        samples = np.array(await driver.capture(n_fft), dtype=float)
        spectrum = np.abs(np.fft.rfft(samples))
        spectrum[0] = 0  # exclude DC
        assert spectrum.max() > 0, f"FTW {ftw}: no tone"
        measured_hz = float(np.argmax(spectrum)) * bin_hz
        expected_hz = ftw * CONFIG.f_clk_hz / MODULUS
        dut._log.info("FTW %d: measured %.0f Hz, expected %.0f Hz", ftw, measured_hz, expected_hz)
        assert abs(measured_hz - expected_hz) <= bin_hz, (
            f"FTW {ftw}: measured {measured_hz:.0f} Hz, expected {expected_hz:.0f} Hz"
        )


@cocotb.test()
async def test_ftw_zero(dut: Any) -> None:
    """FT-05: FTW = 0 holds the phase and output, from phase 0 and from a quarter cycle."""
    driver = DDSDriver(dut, CONFIG)
    n_samples = STIMULUS["zero_samples"]
    # A slow phase drift must have time to reach the next table entry.
    assert n_samples > 1 << (CONFIG.n_acc - CONFIG.p_phase)
    await driver.start_and_reset(0)
    captured = await driver.capture_with_phase(n_samples)
    assert_equal([output for output, _ in captured], [MIDSCALE] * n_samples, "from phase 0")
    assert_equal([phase for _, phase in captured], [0] * n_samples, "phase from 0")

    driver.set_ftw(QUARTER_CYCLE)
    await driver.next_sample_point()
    driver.set_ftw(0)
    captured = await driver.capture_with_phase(n_samples)
    assert_equal([output for output, _ in captured], [PEAK] * n_samples, "from a quarter cycle")
    assert_equal([phase for _, phase in captured], [QUARTER_CYCLE] * n_samples, "quarter phase")


@cocotb.test()
async def test_nyquist(dut: Any) -> None:
    """FT-06: at FTW = 2^(N-1) the output depends on the starting phase."""
    driver = DDSDriver(dut, CONFIG)
    n_samples = STIMULUS["hold_samples"]
    await driver.start_and_reset(NYQUIST_FTW)
    assert_equal(await driver.capture(n_samples), [MIDSCALE] * n_samples, "from phase 0")

    driver.set_reset(True)
    await driver.next_sample_point()
    driver.set_reset(False)
    driver.set_ftw(QUARTER_CYCLE)
    await driver.next_sample_point()
    driver.set_ftw(NYQUIST_FTW)
    expected = [PEAK if index % 2 == 0 else TROUGH for index in range(n_samples)]
    assert_equal(await driver.capture(n_samples), expected, "from a quarter cycle")


@cocotb.test()
async def test_max_ftw(dut: Any) -> None:
    """FT-07: FTW = 2^N - 1 steps the phase back by 1, giving the FTW = 1 wave reversed."""
    driver = DDSDriver(dut, CONFIG)
    max_ftw = MODULUS - 1
    await driver.start_and_reset(max_ftw)
    backward = await driver.capture_with_phase(MODULUS)
    outputs = [output for output, _ in backward]
    phases = [phase for _, phase in backward]
    assert_equal(phases, [-step % MODULUS for step in range(1, MODULUS + 1)], "phase")
    expected = DDSModel.from_config(CONFIG).run(max_ftw, MODULUS)
    assert_equal(outputs, expected.tolist(), "output")

    driver.set_reset(True)
    driver.set_ftw(1)
    await driver.next_sample_point()
    driver.set_reset(False)
    forward = await driver.capture(MODULUS)
    # Sample 0 is phase 0 in both runs. The rest is in opposite time order.
    assert_equal(outputs, [forward[0], *reversed(forward[1:])], "time reversal")


@cocotb.test()
async def test_ftw_change_on_the_fly(dut: Any) -> None:
    """FT-08: changing FTW while running keeps the phase continuous."""
    driver = DDSDriver(dut, CONFIG)
    model = DDSModel.from_config(CONFIG)
    n_samples = STIMULUS["switch_samples"]
    await driver.start_and_reset(0)
    previous_phase = driver.phase
    for ftw in STIMULUS["switch_ftws"]:
        driver.set_ftw(ftw)
        captured = await driver.capture_with_phase(n_samples)
        phases = [previous_phase, *(phase for _, phase in captured)]
        steps = [(after - before) % MODULUS for before, after in zip(phases, phases[1:])]
        assert_equal(steps, [ftw] * n_samples, f"phase step after switch to FTW {ftw}")
        expected = model.run(ftw, n_samples).tolist()
        assert_equal([output for output, _ in captured], expected, f"output at FTW {ftw}")
        previous_phase = phases[-1]


@cocotb.skipif(True, reason="FT-09: the core has no phase offset input")
@cocotb.test()
async def test_phase_offset(dut: Any) -> None:
    """FT-09: not applicable, the core has no phase offset input."""


@cocotb.test()
async def test_reset_mid_run(dut: Any) -> None:
    """FT-10: reset while running clears the core, and it restarts like a new one."""
    driver = DDSDriver(dut, CONFIG)
    ftw = STIMULUS["reset_ftw"]
    await driver.start_and_reset(ftw)
    for _ in range(MODULUS // ftw + 2):  # at most about one output cycle
        await driver.next_sample_point()
        if driver.phase != 0 and driver.output != MIDSCALE:
            break
    last_output = driver.output
    assert driver.phase != 0 and last_output != MIDSCALE, "core is not running"

    driver.set_reset(True)
    await driver.settle()
    assert driver.phase == 0, "phase reset is not asynchronous"
    assert driver.output == last_output, "output changed without a clock edge"

    cycles = STIMULUS["reset_hold_cycles"]
    held = await driver.capture_with_phase(cycles)
    assert held == [(MIDSCALE, 0)] * cycles, f"(output, phase) not held in reset: {held}"

    driver.set_reset(False)
    n_samples = STIMULUS["hold_samples"]
    expected = DDSModel.from_config(CONFIG).run(ftw, n_samples)
    assert_equal(await driver.capture(n_samples), expected.tolist(), "after reset")
