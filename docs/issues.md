# Issues and observations

All results are from simulation or from analysis of the RTL source.

## OBS-1: LUT values are not a correctly rounded sine

- **Status:** fixed in source commit `073bf8e`. Found in `f06efc5`.
- **Where:** `rtl/nco.v`, lookup table `case` statement.
- **How found:** comparing the 32 table entries with `round(128 + A*sin(2*pi*k/32))`,
  and an FFT of one table cycle.
- **Expected:** with the peak amplitude of 125 used by the table, all entries match the
  formula.
- **Actual:** entries are up to 3 LSB too high between the zero crossings and the peaks.
  For example, k=4 is 219 (offset +91) where the formula gives 216 (offset +88). No amplitude
  tried from 120 to 130 matches all entries.
- **Effect:** third harmonic at -39.7 dBc and fifth at -47.5 dBc. A correctly rounded table
  with the same fundamental amplitude (126.8) has a worst harmonic of -51.8 dBc. This limits
  SFDR when there is no phase truncation. With truncation at P=5, the expected worst spur is
  about -30 dBc, which hides it.
- **Fix:** table replaced with `round(128 + 125*sin(2*pi*k/32))`. 24 entries changed. The worst
  harmonic of the table is now -53.7 dBc (13th). The output range is still 3 to 253.
- **Check:** 64 consecutive simulated samples, covering every table entry twice, match the
  formula.

## OBS-2: Output register has no reset

- **Status:** open, RTL not changed.
- **Effect:** the output is unknown until the first clock edge, and holds its old value after
  a mid-run reset until the next edge. The source README documents the start-up case.
