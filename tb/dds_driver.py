"""Helpers for driving the DDS core from cocotb tests."""

from __future__ import annotations

import logging
from typing import Any

from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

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
        self.period_ps = round(1e12 / config.f_clk_hz)

    @property
    def phase(self) -> int:
        """Current phase accumulator value."""
        return int(self.dut.phase.value)

    @property
    def output(self) -> int:
        """Current output code, unsigned offset binary."""
        return int(self.dut.sinewave_output.value)

    async def start(self, ftw: int) -> None:
        """Start the clock with reset low and stop at a falling edge."""
        self.dut.rst.value = 0
        self.set_ftw(ftw)
        Clock(self.dut.clk, self.period_ps, unit="ps").start()
        await self.next_sample_point()

    async def start_and_reset(self, ftw: int) -> None:
        """Start the clock, apply reset and release it.

        The next rising edge is the first one with reset low, which corresponds
        to the first step() of a new model.
        """
        await self.start(ftw)
        self.set_reset(True)
        await self.next_sample_point()
        await self.next_sample_point()
        self.set_reset(False)

    def set_ftw(self, ftw: int) -> None:
        """Set the frequency tuning word. It is used from the next rising edge."""
        self.dut.tuning_word.value = ftw

    def set_reset(self, active: bool) -> None:
        """Drive the active-high reset."""
        self.dut.rst.value = int(active)

    async def next_sample_point(self) -> None:
        """Wait for the next falling edge, after one more active edge."""
        await FallingEdge(self.dut.clk)

    async def settle(self) -> None:
        """Wait a quarter period from a falling edge, before the next active edge."""
        await Timer(self.period_ps // 4, unit="ps")

    async def capture(self, n_samples: int) -> list[int]:
        """Return the output after each of the next n_samples active edges."""
        samples = []
        for _ in range(n_samples):
            await self.next_sample_point()
            samples.append(self.output)
        return samples

    async def capture_with_phase(self, n_samples: int) -> list[tuple[int, int]]:
        """Return (output, phase) after each of the next n_samples active edges."""
        samples = []
        for _ in range(n_samples):
            await self.next_sample_point()
            samples.append((self.output, self.phase))
        return samples
