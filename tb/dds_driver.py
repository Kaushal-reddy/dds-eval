"""Helpers for driving the DDS core from cocotb tests."""

from __future__ import annotations

import logging
from typing import Any

from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from model.dut_config import DutConfig

log = logging.getLogger(__name__)


class DDSDriver:
    """Drives the direct-port interface of the core.

    Inputs change and outputs are read on the falling clock edge, half a period
    away from the active edge, so there is no race with the RTL.
    """

    def __init__(self, dut: Any, config: DutConfig) -> None:
        self.dut = dut
        self.config = config

    def start_clock(self) -> None:
        """Start a free-running clock at the configured frequency."""
        period_ps = round(1e12 / self.config.f_clk_hz)
        log.info("Clock period %d ps", period_ps)
        Clock(self.dut.clk, period_ps, unit="ps").start()

    def set_ftw(self, ftw: int) -> None:
        """Set the frequency tuning word."""
        self.dut.tuning_word.value = ftw

    async def next_sample_point(self) -> None:
        """Wait for the next falling edge, after one more active edge."""
        await FallingEdge(self.dut.clk)

    async def assert_reset(self, cycles: int = 2) -> None:
        """Assert the active-high reset and hold it for whole clock cycles."""
        await FallingEdge(self.dut.clk)
        self.dut.rst.value = 1
        await ClockCycles(self.dut.clk, cycles)
        await FallingEdge(self.dut.clk)

    def release_reset(self) -> None:
        """Release reset. Call at a falling edge."""
        self.dut.rst.value = 0
