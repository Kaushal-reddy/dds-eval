"""Helpers for driving the DDS core from cocotb tests."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

REPO_ROOT = Path(__file__).resolve().parents[1]
DUT_CONFIG_PATH = REPO_ROOT / "configs" / "dut.yaml"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DutConfig:
    """Properties of the design under test, read from configs/dut.yaml."""

    toplevel: str
    sources: list[str]
    f_clk_hz: float
    n_acc: int
    p_phase: int
    d_out: int
    midscale_code: int


def load_dut_config(path: Path = DUT_CONFIG_PATH) -> DutConfig:
    """Read the DUT configuration file."""
    with path.open(encoding="utf-8") as handle:
        return DutConfig(**yaml.safe_load(handle))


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
