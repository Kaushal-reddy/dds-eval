"""Smoke test: the simulator, cocotb and the core work together."""

from __future__ import annotations

from typing import Any

import cocotb

from dds_driver import DDSDriver
from model.dut_config import load_dut_config

N_CYCLES = 64


@cocotb.test()
async def test_reset_and_clock(dut: Any) -> None:
    """Reset clears the phase, then the phase advances by FTW every clock."""
    config = load_dut_config()
    driver = DDSDriver(dut, config)
    modulus = 1 << config.n_acc
    ftw = modulus // 10 + 1  # wraps several times in N_CYCLES

    assert len(dut.phase) == config.n_acc
    assert len(dut.phase_idx) == config.p_phase
    assert len(dut.sinewave_output) == config.d_out

    driver.start_clock()
    driver.set_ftw(ftw)
    await driver.assert_reset()
    assert int(dut.phase.value) == 0
    assert int(dut.sinewave_output.value) == config.midscale_code

    driver.release_reset()
    for cycle in range(1, N_CYCLES + 1):
        await driver.next_sample_point()
        expected = cycle * ftw % modulus
        actual = int(dut.phase.value)
        assert actual == expected, f"cycle {cycle}: phase {actual}, expected {expected}"
