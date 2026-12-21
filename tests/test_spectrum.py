"""Tests of the spectrum analysis with signals whose results are known."""

from __future__ import annotations

import numpy as np
import pytest

from analysis.spectrum import analyse, coherent_ftw, power_spectrum
from model.dds_model import DDSModel
from model.dut_config import load_dut_config

F_CLK_HZ = 100e6
N_FFT = 8192
BIN_HZ = F_CLK_HZ / N_FFT
CYCLES = 1009  # prime
WINDOW = "blackmanharris7"


def tone(cycles: float, amplitude: float = 1.0, phase_rad: float = 0.3) -> np.ndarray:
    """Return a sine with the given number of cycles in the record."""
    return amplitude * np.sin(2 * np.pi * cycles * np.arange(N_FFT) / N_FFT + phase_rad)


@pytest.mark.parametrize("d_out", [8, 10, 12, 14])
@pytest.mark.parametrize(("cycles", "window"), [(CYCLES, None), (CYCLES + 0.37, WINDOW)])
def test_ideal_quantised_sine(d_out: int, cycles: float, window: str | None) -> None:
    """SNR is close to 6.02 * D + 1.76 dB for a full-scale sine."""
    samples = np.rint(tone(cycles, (1 << (d_out - 1)) - 1))
    result = analyse(samples, F_CLK_HZ, d_out, window)
    assert result["snr_db"] == pytest.approx(6.02 * d_out + 1.76, abs=0.5)
    assert result["enob_bits"] == pytest.approx(d_out, abs=0.1)
    assert result["fundamental_dbfs"] == pytest.approx(0, abs=0.08)


@pytest.mark.parametrize(
    ("cycles", "spur_cycles", "window"),
    [(CYCLES, 2500, None), (CYCLES + 0.37, 2500.5, WINDOW)],
)
@pytest.mark.parametrize("level_dbc", [-30, -60, -80])
def test_known_spur(cycles: float, spur_cycles: float, window: str | None, level_dbc: int) -> None:
    """An added spur is found at the right frequency and level."""
    samples = tone(cycles) + tone(spur_cycles, 10 ** (level_dbc / 20))
    result = analyse(samples, F_CLK_HZ, 8, window)
    assert result["largest_spur_hz"] == pytest.approx(spur_cycles * BIN_HZ, abs=0.51 * BIN_HZ)
    assert result["largest_spur_dbc"] == pytest.approx(level_dbc, abs=0.05)
    assert result["sfdr_dbc"] == -result["largest_spur_dbc"]
    assert result["snr_db"] == pytest.approx(-level_dbc, abs=0.3)


def test_top_spurs_are_sorted() -> None:
    """The five largest of six spurs are listed, largest first."""
    levels = {300: -70, 1500: -50, 2222: -65, 3000: -40, 3500: -60, 4000: -55}
    samples = tone(CYCLES) + sum(tone(c, 10 ** (db / 20)) for c, db in levels.items())
    spurs = analyse(samples, F_CLK_HZ, 8)["top_spurs"]
    expected = sorted(levels.items(), key=lambda item: -item[1])[:5]
    assert [s["frequency_hz"] for s in spurs] == pytest.approx([c * BIN_HZ for c, _ in expected])
    assert [s["level_dbc"] for s in spurs] == pytest.approx([db for _, db in expected])


@pytest.mark.parametrize(("cycles", "window"), [(CYCLES, None), (CYCLES + 0.37, WINDOW)])
def test_harmonics_count_in_sinad_only(cycles: float, window: str | None) -> None:
    """A fifth harmonic, aliased past Nyquist, lowers SINAD but not SNR."""
    noise = np.random.default_rng(1).normal(0, 10 ** (-60 / 20) / np.sqrt(2), N_FFT)
    samples = tone(cycles) + tone(5 * cycles, 10 ** (-40 / 20)) + noise
    result = analyse(samples, F_CLK_HZ, 8, window)
    assert result["snr_db"] == pytest.approx(60, abs=0.3)
    assert result["sinad_db"] == pytest.approx(40, abs=0.1)
    assert result["largest_spur_hz"] == pytest.approx((N_FFT - 5 * cycles) * BIN_HZ, abs=BIN_HZ)


@pytest.mark.parametrize("fraction", [-0.5, -0.2, 0.0, 0.37])
def test_windowed_frequency(fraction: float) -> None:
    """With a window the frequency is found to a small fraction of a bin."""
    result = analyse(tone(CYCLES + fraction), F_CLK_HZ, 8, WINDOW)
    assert result["fundamental_hz"] == pytest.approx((CYCLES + fraction) * BIN_HZ, abs=0.01 * BIN_HZ)


@pytest.mark.parametrize("window", [None, WINDOW])
def test_dc_offset_is_ignored(window: str | None) -> None:
    """A large offset, as in offset binary, does not change the result."""
    samples = tone(CYCLES) + tone(2500, 0.01)
    expected = analyse(samples, F_CLK_HZ, 8, window)
    result = analyse(samples + 1000, F_CLK_HZ, 8, window)
    assert result["sfdr_dbc"] == pytest.approx(expected["sfdr_dbc"], abs=1e-3)
    assert result["snr_db"] == pytest.approx(expected["snr_db"], abs=1e-3)


@pytest.mark.parametrize("fraction", [0.0, 0.25, 0.5])
def test_window_leakage(fraction: float) -> None:
    """Leakage of a pure tone outside its main lobe is far below 14-bit noise."""
    result = analyse(tone(CYCLES + fraction), F_CLK_HZ, 14, WINDOW)
    assert result["sinad_db"] > 150


@pytest.mark.parametrize("n_samples", [1000, 1001])
def test_power_adds_up(n_samples: int) -> None:
    """The bins add up to the variance, for even and odd record lengths."""
    samples = np.random.default_rng(2).normal(size=n_samples)
    assert power_spectrum(samples).sum() == pytest.approx(samples.var())


def test_harmonic_on_top_of_fundamental() -> None:
    """At f_clk / 4 the third harmonic aliases onto the fundamental, which must survive."""
    result = analyse(tone(N_FFT // 4) + tone(1500, 0.01), F_CLK_HZ, 8)
    assert result["fundamental_bin"] == N_FFT // 4
    assert result["snr_db"] == pytest.approx(40, abs=0.1)


def test_invalid_input_is_rejected() -> None:
    """No tone, a tone inside the DC lobe and an unknown window are errors."""
    with pytest.raises(ValueError, match="no tone"):
        analyse(np.full(N_FFT, 128), F_CLK_HZ, 8)
    with pytest.raises(ValueError, match="too close to DC"):
        analyse(tone(2), F_CLK_HZ, 8, WINDOW)
    with pytest.raises(ValueError, match="unknown window"):
        analyse(tone(CYCLES), F_CLK_HZ, 8, "hann")


@pytest.mark.parametrize("f_target_hz", [1e3, 1e6, 12.3e6, 49.9e6])
def test_coherent_ftw(f_target_hz: float) -> None:
    """The record holds a whole, odd, prime number of cycles near the target."""
    n_acc = 16
    ftw = coherent_ftw(f_target_hz, F_CLK_HZ, N_FFT, n_acc)
    cycles, remainder = divmod(ftw * N_FFT, 1 << n_acc)
    assert remainder == 0
    assert cycles > 2 and all(cycles % n for n in range(2, cycles))
    assert abs(cycles * BIN_HZ - f_target_hz) < 20 * BIN_HZ


def test_coherent_ftw_rejects_bad_input() -> None:
    """Record lengths and frequencies that cannot work are errors."""
    for f_target_hz, n_fft in [(1e6, 1000), (1e6, 1 << 17), (0, N_FFT), (50e6, N_FFT)]:
        with pytest.raises(ValueError):
            coherent_ftw(f_target_hz, F_CLK_HZ, n_fft, 16)


def test_golden_model_with_phase_truncation() -> None:
    """The largest truncation spur of a 2^P entry table is 1 / (2^P - 1)."""
    config = load_dut_config()
    ftw = coherent_ftw(config.f_clk_hz / 10, config.f_clk_hz, N_FFT, config.n_acc)
    samples = DDSModel.from_config(config).run(ftw, N_FFT)
    result = analyse(samples, config.f_clk_hz, config.d_out)
    assert result["fundamental_hz"] == pytest.approx(ftw * config.f_clk_hz / (1 << config.n_acc))
    theory_dbc = 20 * np.log10((1 << config.p_phase) - 1)
    assert result["sfdr_dbc"] == pytest.approx(theory_dbc, abs=0.2)


def test_golden_model_without_phase_truncation() -> None:
    """The largest spur is the 13th harmonic at -53.7 dBc, as in docs/issues.md."""
    config = load_dut_config()
    ftw = 1 << (config.n_acc - config.p_phase)
    result = analyse(DDSModel.from_config(config).run(ftw, N_FFT), config.f_clk_hz, config.d_out)
    assert result["sfdr_dbc"] == pytest.approx(53.7, abs=0.05)
    assert result["largest_spur_hz"] == pytest.approx(13 * result["fundamental_hz"])
