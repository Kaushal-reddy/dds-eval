"""Tests of the sweep helpers. No simulator needed."""

from __future__ import annotations

from dataclasses import replace

import pytest

from analysis.spectrum import analyse
from analysis.sweep import resolve_ftw, truncation_sfdr_dbc, untruncated_ftw
from model.dds_model import DDSModel
from model.dut_config import load_dut_config

CONFIG = load_dut_config()


@pytest.mark.parametrize("p_phase", [5, 8, 10, 12])
def test_untruncated_ftw(p_phase: int) -> None:
    """The truncated bits are zero, the multiple is odd and the target is close."""
    config = replace(CONFIG, p_phase=p_phase)
    ftw = untruncated_ftw(5e6, config)
    multiple, remainder = divmod(ftw, 1 << (config.n_acc - p_phase))
    assert remainder == 0 and multiple % 2 == 1
    assert abs(ftw * config.f_clk_hz / (1 << config.n_acc) - 5e6) <= config.f_clk_hz / (1 << p_phase)


def test_noncoherent_record_needs_window() -> None:
    """A non-coherent record without a window is rejected."""
    case = {"name": "x", "ftw": 7001, "n_samples": 8192, "window": None}
    with pytest.raises(ValueError, match="not coherent"):
        resolve_ftw(case, CONFIG)
    assert resolve_ftw({**case, "window": "blackmanharris7"}, CONFIG) == 7001
    assert resolve_ftw({**case, "n_samples": 65536}, CONFIG) == 7001


@pytest.mark.parametrize("ftw", [7001, 7000, 8192 - 1024, 6144])
def test_truncation_theory(ftw: int) -> None:
    """Theory matches the model with a fine table, for short and long repeats."""
    config = replace(CONFIG, p_phase=5, d_out=16)
    theory_dbc = truncation_sfdr_dbc(ftw, config)
    result = analyse(DDSModel.from_config(config).run(ftw, 65536), config.f_clk_hz, config.d_out)
    if theory_dbc == float("inf"):
        assert result["sfdr_dbc"] > 90
    else:
        assert result["sfdr_dbc"] == pytest.approx(theory_dbc, abs=0.05)
