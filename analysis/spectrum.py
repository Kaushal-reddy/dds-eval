"""Single-tone spectrum analysis: frequency, SFDR, SNR, SINAD, ENOB and spurs.

Definitions used here:

- Powers are mean-square values from a one-sided FFT, so the bins add up to the
  power of the signal.
- The power of a tone is the sum over its main lobe. Without a window, the
  record must hold a whole number of cycles and the main lobe is one bin.
- SINAD: fundamental against everything else except DC.
- SNR: as SINAD, but without harmonics 2 to 6. Other spurs, such as phase
  truncation spurs, count as noise.
- SFDR: fundamental against the largest spur, harmonics included.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import ArrayLike

HARMONICS = range(2, 7)
N_TOP_SPURS = 5
N_SPUR_CANDIDATES = 20

# 7-term Blackman-Harris
BLACKMAN_HARRIS_7_COEFFICIENTS = (
    0.27105140069342,
    -0.43329793923448,
    0.21812299954311,
    -0.06592544638803,
    0.01081174209837,
    -0.00077658482522,
    0.00001388721735,
)

# Bins on each side of the peak that belong to the main lobe
MAIN_LOBE_HALF_WIDTH = {None: 0, "blackmanharris7": 7}


def make_window(name: str | None, n_samples: int) -> np.ndarray:
    """Return a periodic window. None is rectangular.

    The 7-term Blackman-Harris window has side lobes below -160 dB. The common
    4-term version is not enough here: its leakage adds up to about -87 dBc,
    close to the quantisation noise of a 14-bit output (-86 dBc).
    """
    if name is None:
        return np.ones(n_samples)
    if name != "blackmanharris7":
        raise ValueError(f"unknown window {name!r}, use one of {list(MAIN_LOBE_HALF_WIDTH)}")
    angle_rad = 2 * np.pi * np.arange(n_samples) / n_samples
    terms = [c * np.cos(k * angle_rad) for k, c in enumerate(BLACKMAN_HARRIS_7_COEFFICIENTS)]
    return np.sum(terms, axis=0)


def power_spectrum(samples: ArrayLike, window: str | None = None) -> np.ndarray:
    """Return the one-sided power spectrum with the mean removed.

    The sum over all bins is the mean-square value of the windowed signal,
    corrected for the power of the window.
    """
    values = np.asarray(samples, dtype=float)
    weights = make_window(window, len(values))
    values = values - np.average(values, weights=weights)
    power = np.abs(np.fft.rfft(values * weights)) ** 2 / (len(values) * np.sum(weights**2))
    # Every bin except DC and Nyquist also stands for its negative frequency.
    power[1 : (len(values) + 1) // 2] *= 2
    return power


def analyse(
    samples: ArrayLike, f_clk_hz: float, d_out: int, window: str | None = None
) -> dict[str, Any]:
    """Measure the quality of a single tone.

    With window=None the record must hold a whole number of cycles (see
    coherent_ftw). Use window="blackmanharris7" for any other record.

    With a window, spurs closer together than the main lobe are reported as one.

    Returns a dict with fundamental_hz, fundamental_bin, fundamental_dbfs,
    largest_spur_hz, largest_spur_dbc, sfdr_dbc, snr_db, sinad_db, enob_bits and
    top_spurs (a list of {"frequency_hz", "level_dbc"}, largest first).
    0 dBFS is a sine with a peak of 2^(d_out-1) codes.
    """
    n_samples = len(np.asarray(samples))
    power = power_spectrum(samples, window)
    half_width = MAIN_LOBE_HALF_WIDTH[window]
    bin_hz = f_clk_hz / n_samples

    searchable = power.copy()
    searchable[: half_width + 1] = 0  # DC
    if searchable.max() <= 0:
        raise ValueError("the samples contain no tone")
    fundamental_bin = int(np.argmax(searchable))
    if fundamental_bin <= 2 * half_width:
        raise ValueError("the fundamental is too close to DC for this window and record length")

    lobe = _lobe(fundamental_bin, half_width, len(power))
    fundamental_power = float(power[lobe].sum())
    # The centre of the lobe gives the frequency to a fraction of a bin.
    fundamental_position = float(np.average(np.arange(len(power))[lobe], weights=power[lobe]))

    residual = searchable
    residual[lobe] = 0
    noise = residual.copy()
    for harmonic in HARMONICS:
        position = _alias(harmonic * fundamental_position, n_samples)
        noise[_lobe(round(position), half_width, len(power))] = 0

    full_scale_power = (1 << (d_out - 1)) ** 2 / 2
    spurs = [
        {
            "frequency_hz": spur_bin * bin_hz,
            "level_dbc": _ratio_db(spur_power, fundamental_power),
        }
        for spur_bin, spur_power in _find_spurs(residual, half_width)
    ]
    largest = spurs[0] if spurs else {"frequency_hz": float("nan"), "level_dbc": -np.inf}
    sinad_db = _ratio_db(fundamental_power, float(residual.sum()))
    return {
        "fundamental_hz": fundamental_position * bin_hz,
        "fundamental_bin": fundamental_bin,
        "fundamental_dbfs": _ratio_db(fundamental_power, full_scale_power),
        "largest_spur_hz": largest["frequency_hz"],
        "largest_spur_dbc": largest["level_dbc"],
        "sfdr_dbc": -largest["level_dbc"],
        "snr_db": _ratio_db(fundamental_power, float(noise.sum())),
        "sinad_db": sinad_db,
        "enob_bits": (sinad_db - 1.76) / 6.02,
        "top_spurs": spurs[:N_TOP_SPURS],
    }


def coherent_ftw(f_target_hz: float, f_clk_hz: float, n_fft: int, n_acc: int) -> int:
    """Return the FTW near f_target_hz that gives coherent sampling.

    The record of n_fft samples then holds an odd prime number of cycles, so all
    its samples are at different phases. n_fft must be a power of two.
    """
    if n_fft < 8 or n_fft & (n_fft - 1) or n_fft > 1 << n_acc:
        raise ValueError("n_fft must be a power of two from 8 to 2^n_acc")
    if not 0 < f_target_hz < f_clk_hz / 2:
        raise ValueError("f_target_hz must be between 0 and f_clk_hz / 2")
    target_cycles = f_target_hz / f_clk_hz * n_fft
    primes = [n for n in range(3, n_fft // 2, 2) if _is_odd_prime(n)]
    cycles = min(primes, key=lambda prime: abs(prime - target_cycles))
    return cycles * ((1 << n_acc) // n_fft)


def _lobe(centre: int, half_width: int, n_bins: int) -> slice:
    """Return the bins of a main lobe, cut off at the ends of the spectrum."""
    return slice(max(centre - half_width, 0), min(centre + half_width + 1, n_bins))


def _alias(position: float, n_samples: int) -> float:
    """Fold a frequency in bins into the range 0 to n_samples / 2."""
    position %= n_samples
    return min(position, n_samples - position)


def _find_spurs(residual: np.ndarray, half_width: int) -> list[tuple[int, float]]:
    """Return (bin, power) of the strongest spurs, largest first."""
    remaining = residual.copy()
    spurs = []
    for _ in range(N_SPUR_CANDIDATES):
        spur_bin = int(np.argmax(remaining))
        if remaining[spur_bin] <= 0:
            break
        lobe = _lobe(spur_bin, half_width, len(remaining))
        spurs.append((spur_bin, float(remaining[lobe].sum())))
        remaining[lobe] = 0
    return sorted(spurs, key=lambda spur: spur[1], reverse=True)


def _ratio_db(numerator: float, denominator: float) -> float:
    """Return a power ratio in dB. A zero power gives plus or minus infinity."""
    if denominator <= 0:
        return float("inf")
    if numerator <= 0:
        return float("-inf")
    return float(10 * np.log10(numerator / denominator))


def _is_odd_prime(number: int) -> bool:
    """Return True for odd primes."""
    if number < 3 or number % 2 == 0:
        return False
    return all(number % divisor for divisor in range(3, int(number**0.5) + 1, 2))
