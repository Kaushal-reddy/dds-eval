"""Tests of the golden model. No simulator needed."""

from __future__ import annotations

import re

import numpy as np
import pytest

from model.dds_model import DDSModel
from model.dut_config import REPO_ROOT, load_dut_config

CONFIG = load_dut_config()
MODULUS = 1 << CONFIG.n_acc
NYQUIST_FTW = MODULUS // 2
FTWS = [1, MODULUS >> CONFIG.p_phase, MODULUS // 10 + 1, 20011, NYQUIST_FTW - 1]


@pytest.fixture
def model() -> DDSModel:
    return DDSModel.from_config(CONFIG)


@pytest.mark.parametrize("ftw", FTWS)
def test_frequency_matches_formula(model: DDSModel, ftw: int) -> None:
    """Over 2^N samples the FFT bin width is f_clk / 2^N, so the peak bin is FTW."""
    samples = model.run(ftw, MODULUS)
    spectrum = np.abs(np.fft.rfft(samples - samples.mean()))
    f_out_hz = np.argmax(spectrum) * CONFIG.f_clk_hz / MODULUS
    assert f_out_hz == pytest.approx(ftw * CONFIG.f_clk_hz / MODULUS)


def test_ftw_zero_is_constant(model: DDSModel) -> None:
    """FTW = 0 holds the output, from reset and from a non-zero phase."""
    assert np.all(model.run(0, 1000) == CONFIG.midscale_code)
    model.run(MODULUS // 4, 1)
    assert np.all(model.run(0, 1000) == CONFIG.midscale_code + CONFIG.amplitude_codes)


@pytest.mark.parametrize("ftw", FTWS)
def test_output_range(model: DDSModel, ftw: int) -> None:
    """Outputs stay within the table peaks, which fit in d_out bits."""
    samples = model.run(ftw, MODULUS)
    assert samples.min() >= CONFIG.midscale_code - CONFIG.amplitude_codes >= 0
    assert samples.max() <= CONFIG.midscale_code + CONFIG.amplitude_codes < 1 << CONFIG.d_out


def test_step_and_run_agree() -> None:
    """step() and run() give the same samples and state, including FTW changes."""
    stepped = DDSModel.from_config(CONFIG)
    vectorised = DDSModel.from_config(CONFIG)
    for ftw in [*FTWS, 0, MODULUS - 1]:
        expected = [stepped.step(ftw) for _ in range(777)]
        assert vectorised.run(ftw, 777).tolist() == expected
        assert (vectorised.phase, vectorised.output) == (stepped.phase, stepped.output)


def test_latency_is_two_edges(model: DDSModel) -> None:
    """A quarter-cycle FTW after reset reaches the output on the second edge."""
    assert model.step(MODULUS // 4) == CONFIG.midscale_code
    assert model.step(MODULUS // 4) == CONFIG.midscale_code + CONFIG.amplitude_codes


def test_reset(model: DDSModel) -> None:
    """reset() restores the state of a new model."""
    model.run(MODULUS // 10 + 1, 100)
    model.reset()
    assert (model.phase, model.output) == (0, CONFIG.midscale_code)


def test_table_matches_original_rtl(model: DDSModel) -> None:
    """The table computed from the formula equals the original typed-in table."""
    path = REPO_ROOT / "tb" / "reference" / "nco_original.v"
    source = path.read_text(encoding="utf-8")
    entries = re.findall(r"\d+'d(\d+)\s*:\s*lookup_table_out\s*=\s*\d+'d(\d+)", source)
    assert {int(k): int(v) for k, v in entries} == dict(enumerate(model.table.tolist()))


@pytest.mark.parametrize("ftw", [-1, MODULUS])
def test_ftw_out_of_range_is_rejected(model: DDSModel, ftw: int) -> None:
    """An FTW wider than the port is an error, not a silent wrap."""
    with pytest.raises(ValueError):
        model.step(ftw)
    with pytest.raises(ValueError):
        model.run(ftw, 10)
