"""Loads the properties of the design under test from configs/dut.yaml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DUT_CONFIG_PATH = REPO_ROOT / "configs" / "dut.yaml"


@dataclass(frozen=True)
class DutConfig:
    """Properties of the design under test. Widths are in bits."""

    toplevel: str
    sources: list[str]
    f_clk_hz: float
    n_acc: int
    p_phase: int
    d_out: int
    midscale_code: int
    amplitude_codes: int


def load_dut_config(path: Path = DUT_CONFIG_PATH) -> DutConfig:
    """Read the DUT configuration file."""
    with path.open(encoding="utf-8") as handle:
        return DutConfig(**yaml.safe_load(handle))
