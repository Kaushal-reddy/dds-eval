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
    headroom_codes: int

    @property
    def midscale_code(self) -> int:
        """Offset binary code for zero."""
        return 1 << (self.d_out - 1)

    @property
    def amplitude_codes(self) -> int:
        """Peak of the sine table above and below mid-scale."""
        return self.midscale_code - self.headroom_codes


def load_dut_config(path: Path = DUT_CONFIG_PATH) -> DutConfig:
    """Read the DUT configuration file."""
    with path.open(encoding="utf-8") as handle:
        return DutConfig(**yaml.safe_load(handle))
