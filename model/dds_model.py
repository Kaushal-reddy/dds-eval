"""Bit-accurate model of the DDS core in rtl/nco.v.

The model holds the same two registers as the RTL: the phase accumulator and the
output register. One call to step() is one rising clock edge with reset low.
"""

from __future__ import annotations

import numpy as np

from model.dut_config import DutConfig


def sine_table(p_phase: int, d_out: int, amplitude_codes: int) -> np.ndarray:
    """Return a full-cycle sine table in unsigned offset binary.

    Entry k is round(2^(d_out-1) + amplitude_codes * sin(2*pi*k / 2^p_phase)).
    """
    size = 1 << p_phase
    angle_rad = 2 * np.pi * np.arange(size) / size
    midscale = 1 << (d_out - 1)
    return np.rint(midscale + amplitude_codes * np.sin(angle_rad)).astype(np.int64)


class DDSModel:
    """Golden model of the core.

    Only what the RTL implements is supported: a full-cycle table and unsigned
    offset binary output. The core has no phase offset input.
    """

    def __init__(
        self,
        n_acc: int,
        p_phase: int,
        d_out: int,
        amplitude_codes: int,
        lut_mode: str = "full",
        signed: bool = False,
    ) -> None:
        if lut_mode != "full" or signed:
            raise ValueError("the RTL has only a full-cycle table and unsigned output")
        if not 1 <= p_phase <= n_acc:
            raise ValueError("p_phase must be between 1 and n_acc")
        if not 0 < amplitude_codes < 1 << (d_out - 1):
            raise ValueError("amplitude_codes does not fit in d_out bits")
        self.n_acc = n_acc
        self.p_phase = p_phase
        self.d_out = d_out
        self.table = sine_table(p_phase, d_out, amplitude_codes)
        self._modulus = 1 << n_acc
        self._truncated_bits = n_acc - p_phase
        self.reset()

    @classmethod
    def from_config(cls, config: DutConfig) -> DDSModel:
        """Build the model for the design described by a DutConfig."""
        return cls(config.n_acc, config.p_phase, config.d_out, config.amplitude_codes)

    def reset(self) -> None:
        """Set the state reached after reset is held for at least one clock edge."""
        self.phase = 0
        self.output = int(self.table[0])

    def step(self, ftw: int) -> int:
        """Apply one clock edge and return the output register after it.

        The output uses the phase from before the edge, so a new FTW reaches the
        output on the second edge.
        """
        self._check_ftw(ftw)
        self.output = int(self.table[self.phase >> self._truncated_bits])
        self.phase = (self.phase + ftw) % self._modulus
        return self.output

    def run(self, ftw: int, n_samples: int) -> np.ndarray:
        """Return the outputs of n_samples clock edges at a constant FTW.

        Gives the same result and end state as n_samples calls to step().
        """
        self._check_ftw(ftw)
        if n_samples <= 0:
            raise ValueError("n_samples must be positive")
        phases = (self.phase + ftw * np.arange(n_samples, dtype=np.int64)) % self._modulus
        samples = self.table[phases >> self._truncated_bits]
        self.phase = (self.phase + ftw * n_samples) % self._modulus
        self.output = int(samples[-1])
        return samples

    def _check_ftw(self, ftw: int) -> None:
        if not 0 <= ftw < self._modulus:
            raise ValueError(f"FTW {ftw} does not fit in {self.n_acc} bits")
