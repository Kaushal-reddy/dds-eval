"""The parameterised core at its default widths equals the original core."""

from __future__ import annotations

import random
from typing import Any

import cocotb
from cocotb.triggers import FallingEdge

from dds_driver import DDSDriver
from model.dut_config import load_dut_config

N_CLOCKS = 100_000
FTW_CHANGE_PROBABILITY = 0.02
RESET_PROBABILITY = 0.002


@cocotb.test()
async def test_matches_original_core(dut: Any) -> None:
    """Same outputs and phase as the original, with random FTW changes and resets."""
    config = load_dut_config()
    rng = random.Random(1)
    # The first wait covers one active edge; the reset state is compared from then on.
    await DDSDriver(dut, config).start_and_reset(0)
    table_entries = set()
    for clock in range(N_CLOCKS):
        if rng.random() < FTW_CHANGE_PROBABILITY:
            dut.tuning_word.value = rng.randrange(1 << config.n_acc)
        dut.rst.value = int(rng.random() < RESET_PROBABILITY)
        await FallingEdge(dut.clk)
        new = (int(dut.output_new.value), int(dut.dut.phase.value))
        original = (int(dut.output_original.value), int(dut.reference.phase.value))
        assert new == original, f"clock {clock}: new {new}, original {original}"
        table_entries.add(int(dut.dut.phase_idx.value))
    assert len(table_entries) == 1 << config.p_phase, "not every table entry was used"
