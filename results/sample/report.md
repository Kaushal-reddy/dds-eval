# DDS core evaluation report

**All results are from RTL simulation (Icarus Verilog and cocotb). Nothing was measured on
hardware.**

- Generated: 2026-12-21 14:08
- Repo version: `0c801ed5`
- Design: `nco`, accumulator N = 16, table address P = 5,
  output D = 8 bits, clock 50 MHz
- Frequency resolution: 762.9 Hz

## Functional tests

8 passed, 0 failed, 2 skipped. Stimulus and pass
criteria are in the [test plan](../../docs/test_plan.md).

| ID | Test | Purpose | Result |
| --- | --- | --- | --- |
| FT-01 | `test_reset` | Known state after reset | PASS |
| FT-02 | `test_register_access` | FTW and phase write/read-back | SKIP |
| FT-03 | `test_matches_model` | Sample-exact behaviour | PASS |
| FT-04 | `test_output_frequency` | Frequency formula | PASS |
| FT-05 | `test_ftw_zero` | Constant output at FTW = 0 | PASS |
| FT-06 | `test_nyquist` | Behaviour at FTW = 2^(N-1) | PASS |
| FT-07 | `test_max_ftw` | Accumulator wrap at FTW = 2^N - 1 | PASS |
| FT-08 | `test_ftw_change_on_the_fly` | Phase-continuous frequency change | PASS |
| FT-09 | `test_phase_offset` | Phase offset input | SKIP |
| FT-10 | `test_reset_mid_run` | Reset during operation | PASS |

Skipped tests need inputs that the core does not have.

## Output waveform

![RTL and model output](report_plots/time_domain.png)

## Spectra of the original design

P = 5, D = 8. The noise floor of the first plot is below the plotted range,
because the output repeats every 32 samples and has energy only at its harmonics.
Long records are drawn as the largest level in each group of neighbouring bins.

![Spectrum, coherent, no phase truncation](report_plots/spectrum_coherent_no_truncation.png)

![Spectrum, coherent, with phase truncation](report_plots/spectrum_coherent_with_truncation.png)

![Spectrum, non-coherent, windowed, with phase truncation](report_plots/spectrum_noncoherent_windowed.png)

## Effect of table size and output width

![SFDR against P](report_plots/sfdr_vs_p.png)

![SNR against D](report_plots/snr_vs_d.png)

## Discussion

### Where the results match theory

- **Phase truncation sets SFDR.** At D = 14, SFDR is within 0.01 dB of the
  truncation theory at every P. The rule of 6.02 × P is a close approximation of it.
- **Phase truncation also sets SNR.** A uniform phase error gives an SNR of 6.02 × P - 5.17 dB. At
  D = 14 the results are within 0.03 dB of this.
- **Without truncation, output width sets SNR.** For P above 5, SNR is within
  0.3 dB of 6.02 × D + 1.76.
- **Frequency is exact.** The largest measured error is 1.0 Hz, in a windowed
  record. It comes from the measurement, because the samples equal the model.

### Where the results differ, and why

- **Coarse output with a large table.** At P = 12 and D = 8, SFDR is
  67.5 dBc, below the truncation theory of 72.2 dBc.
  The spurs from rounding to 8 bits are then larger than the truncation spurs.
- **Small table without truncation.** At P = 5, SNR is up to 4.7 dB above
  6.02 × D + 1.76. The theory assumes random rounding errors. A table of 32 entries has only
  32 fixed errors, which repeat every cycle, so the result depends on those entries.
- **Coherent and windowed results.** SFDR from the two methods agrees within
  0.05 dB at D = 14, but differs by up to
  1.3 dB elsewhere. The windowed record is 8 times shorter, and spurs closer
  than the main lobe of the window are measured as one. This matters when many small rounding
  spurs lie close together.
- **Table peak below full scale.** The peak is 3 codes below 2^(D-1), so the
  fundamental is at -0.23 dBFS at D = 8. The loss shrinks as D
  grows.

The core has a full-cycle table, so quarter-wave symmetry has no effect here.

### What this means for the original design

With P = 5 and D = 8, SFDR is 29.8 dBc and ENOB is
3.8 bits with phase truncation. This applies to every FTW that is not a multiple
of 2^(N-P) = 2048. The table is the limit:

- Widening only the output to 14 bits leaves SFDR at 29.8 dBc.
- Enlarging only the table to 1024 entries (P = 10) gives 60.2 dBc and
  7.8 bits.

## Characterisation results

48 captures. Every sample of every capture equals the golden model. "None" means that phase
truncation adds no spurs in that case.

### Coherent, no phase truncation

| P | D | FTW | SFDR (dBc) | Truncation theory (dBc) | SNR (dB) | Quantisation theory (dB) | SINAD (dB) | ENOB (bits) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 8 | 6144 | 53.7 | none | 50.1 | 49.9 | 48.6 | 7.8 |
| 5 | 10 | 6144 | 68.5 | none | 66.6 | 62.0 | 65.3 | 10.6 |
| 5 | 12 | 6144 | 77.8 | none | 78.7 | 74.0 | 75.2 | 12.2 |
| 5 | 14 | 6144 | 90.9 | none | 87.1 | 86.0 | 85.6 | 13.9 |
| 8 | 8 | 6400 | 60.5 | none | 49.9 | 49.9 | 49.4 | 7.9 |
| 8 | 10 | 6400 | 71.1 | none | 62.1 | 62.0 | 61.9 | 10.0 |
| 8 | 12 | 6400 | 84.3 | none | 73.9 | 74.0 | 73.8 | 12.0 |
| 8 | 14 | 6400 | 95.7 | none | 85.8 | 86.0 | 85.7 | 14.0 |
| 10 | 8 | 6592 | 65.8 | none | 49.8 | 49.9 | 49.8 | 8.0 |
| 10 | 10 | 6592 | 75.5 | none | 62.0 | 62.0 | 61.8 | 10.0 |
| 10 | 12 | 6592 | 87.9 | none | 73.9 | 74.0 | 73.9 | 12.0 |
| 10 | 14 | 6592 | 98.6 | none | 85.9 | 86.0 | 85.9 | 14.0 |
| 12 | 8 | 6544 | 67.0 | none | 49.8 | 49.9 | 49.8 | 8.0 |
| 12 | 10 | 6544 | 79.4 | none | 62.0 | 62.0 | 62.0 | 10.0 |
| 12 | 12 | 6544 | 92.4 | none | 73.9 | 74.0 | 73.9 | 12.0 |
| 12 | 14 | 6544 | 106.3 | none | 86.0 | 86.0 | 86.0 | 14.0 |

### Coherent, with phase truncation

| P | D | FTW | SFDR (dBc) | Truncation theory (dBc) | SNR (dB) | Quantisation theory (dB) | SINAD (dB) | ENOB (bits) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 8 | 7001 | 29.8 | 29.8 | 24.9 | 49.9 | 24.9 | 3.8 |
| 5 | 10 | 7001 | 29.8 | 29.8 | 24.9 | 62.0 | 24.9 | 3.8 |
| 5 | 12 | 7001 | 29.8 | 29.8 | 24.9 | 74.0 | 24.9 | 3.8 |
| 5 | 14 | 7001 | 29.8 | 29.8 | 24.9 | 86.0 | 24.9 | 3.8 |
| 8 | 8 | 7001 | 48.1 | 48.1 | 42.2 | 49.9 | 42.1 | 6.7 |
| 8 | 10 | 7001 | 48.1 | 48.1 | 42.9 | 62.0 | 42.9 | 6.8 |
| 8 | 12 | 7001 | 48.1 | 48.1 | 43.0 | 74.0 | 43.0 | 6.8 |
| 8 | 14 | 7001 | 48.1 | 48.1 | 43.0 | 86.0 | 43.0 | 6.8 |
| 10 | 8 | 7001 | 60.2 | 60.2 | 48.7 | 49.9 | 48.7 | 7.8 |
| 10 | 10 | 7001 | 60.2 | 60.2 | 54.2 | 62.0 | 54.2 | 8.7 |
| 10 | 12 | 7001 | 60.2 | 60.2 | 55.0 | 74.0 | 55.0 | 8.8 |
| 10 | 14 | 7001 | 60.2 | 60.2 | 55.0 | 86.0 | 55.0 | 8.8 |
| 12 | 8 | 7001 | 67.5 | 72.2 | 49.7 | 49.9 | 49.7 | 8.0 |
| 12 | 10 | 7001 | 72.2 | 72.2 | 60.8 | 62.0 | 60.8 | 9.8 |
| 12 | 12 | 7001 | 72.2 | 72.2 | 66.3 | 74.0 | 66.3 | 10.7 |
| 12 | 14 | 7001 | 72.2 | 72.2 | 67.0 | 86.0 | 67.0 | 10.8 |

### Non-coherent, windowed, with phase truncation

| P | D | FTW | SFDR (dBc) | Truncation theory (dBc) | SNR (dB) | Quantisation theory (dB) | SINAD (dB) | ENOB (bits) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 8 | 7001 | 29.8 | 29.8 | 24.9 | 49.9 | 24.9 | 3.8 |
| 5 | 10 | 7001 | 29.8 | 29.8 | 24.9 | 62.0 | 24.9 | 3.8 |
| 5 | 12 | 7001 | 29.8 | 29.8 | 24.9 | 74.0 | 24.9 | 3.8 |
| 5 | 14 | 7001 | 29.8 | 29.8 | 24.9 | 86.0 | 24.9 | 3.8 |
| 8 | 8 | 7001 | 48.1 | 48.1 | 42.2 | 49.9 | 42.1 | 6.7 |
| 8 | 10 | 7001 | 48.1 | 48.1 | 42.9 | 62.0 | 42.9 | 6.8 |
| 8 | 12 | 7001 | 48.1 | 48.1 | 43.0 | 74.0 | 43.0 | 6.8 |
| 8 | 14 | 7001 | 48.1 | 48.1 | 43.0 | 86.0 | 43.0 | 6.8 |
| 10 | 8 | 7001 | 59.3 | 60.2 | 48.8 | 49.9 | 48.7 | 7.8 |
| 10 | 10 | 7001 | 59.8 | 60.2 | 54.3 | 62.0 | 54.2 | 8.7 |
| 10 | 12 | 7001 | 60.2 | 60.2 | 55.0 | 74.0 | 55.0 | 8.8 |
| 10 | 14 | 7001 | 60.2 | 60.2 | 55.0 | 86.0 | 55.0 | 8.8 |
| 12 | 8 | 7001 | 66.3 | 72.2 | 49.8 | 49.9 | 49.7 | 8.0 |
| 12 | 10 | 7001 | 72.7 | 72.2 | 61.1 | 62.0 | 60.9 | 9.8 |
| 12 | 12 | 7001 | 72.0 | 72.2 | 66.2 | 74.0 | 66.1 | 10.7 |
| 12 | 14 | 7001 | 72.1 | 72.2 | 67.0 | 86.0 | 67.0 | 10.8 |

## Issues found

| ID | Issue | Status |
| --- | --- | --- |
| OBS-1 | LUT values are not a correctly rounded sine | fixed in source commit `073bf8e`. Found in `f06efc5`. |
| OBS-2 | Output register has no reset | open, RTL not changed. |

Details are in [issues.md](../../docs/issues.md). Changes to the RTL are in
[rtl_changes.md](../../docs/rtl_changes.md).

## Next steps

- Measure on hardware: KV260 with a DAC, and a scope or spectrum analyser. The DAC and clock
  jitter will add spurs and noise that are not in these results.
- Phase dithering, to turn truncation spurs into noise.
- Phase-to-amplitude compression, such as a quarter-wave table, to get a larger P in the same
  memory.
- Taylor-series correction, to use the truncated phase bits without a larger table.
