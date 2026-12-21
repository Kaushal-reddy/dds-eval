# DDS core evaluation

This project evaluates a Verilog direct digital synthesiser (DDS) core the way a silicon
evaluation team evaluates an FPGA prototype: functional tests first, then characterisation of
the output against theory. Python tests drive the RTL through cocotb and compare it, sample by
sample, with a bit-accurate model.

**All results are from RTL simulation. Nothing was measured on hardware.**

## Results in short

- All 8 applicable functional tests pass. Two planned tests are skipped, because the core has no
  register interface and no phase offset input.
- Every sample of all 48 characterisation captures equals the golden model.
- The 32-entry sine table limits the original design. With phase truncation it reaches 29.8 dBc
  SFDR and 3.8 effective bits from an 8-bit output.
- A 1024-entry table with the same 8-bit output would reach 60.2 dBc and 7.8 bits. Widening only
  the output to 14 bits would leave SFDR at 29.8 dBc.

The full report is in [results/sample/report.md](results/sample/report.md).

## DDS background

A DDS makes a sine wave from a phase accumulator and a lookup table. On every clock the
accumulator adds the frequency tuning word (FTW), and its top bits select a table entry.

| Quantity | Formula | This core |
|---|---|---|
| Accumulator | `acc[n+1] = (acc[n] + FTW) mod 2^N` | N = 16 |
| Output frequency | `FTW * f_clk / 2^N` | 50 MHz clock |
| Frequency resolution | `f_clk / 2^N` | 763 Hz |
| Table address | top P bits of the accumulator | P = 5, 32 entries |
| Output | D bits, unsigned offset binary | D = 8 |

Two effects limit the quality of the output:

- **Phase truncation.** The lower N-P bits of the phase do not reach the table. This gives
  spurs, the largest at about `-6.02 * P` dBc, unless the lower N-P bits of FTW are zero.
- **Amplitude quantisation.** Rounding to D bits limits SNR to about `6.02 * D + 1.76` dB.

SFDR (spurious-free dynamic range) is the ratio of the wanted tone to the largest spur. SNR is
the ratio of the tone to all the noise together. ENOB is the number of bits an ideal converter
would need for the same quality.

## Tool flow

```mermaid
flowchart LR
    RTL[Verilog RTL] --> SIM[Icarus Verilog]
    SIM <--> TB[cocotb tests]
    MODEL[Golden model] <--> TB
    TB --> FFT[numpy FFT analysis]
    FFT --> REPORT[Report and plots]
```

## Functional tests

| ID | Test | Checks | Result |
|---|---|---|---|
| FT-01 | `test_reset` | Known state after reset | PASS |
| FT-02 | `test_register_access` | Register write and read-back | skipped |
| FT-03 | `test_matches_model` | Every sample equals the model | PASS |
| FT-04 | `test_output_frequency` | Frequency formula | PASS |
| FT-05 | `test_ftw_zero` | Constant output at FTW = 0 | PASS |
| FT-06 | `test_nyquist` | FTW = 2^(N-1) | PASS |
| FT-07 | `test_max_ftw` | Accumulator wrap at FTW = 2^N - 1 | PASS |
| FT-08 | `test_ftw_change_on_the_fly` | Phase-continuous frequency change | PASS |
| FT-09 | `test_phase_offset` | Phase offset input | skipped |
| FT-10 | `test_reset_mid_run` | Reset during operation | PASS |

Stimulus and pass criteria are in the [test plan](docs/test_plan.md).

The tests themselves are checked by fault injection. Five faults, such as one wrong table entry
or a missing reset, are put into temporary copies of the RTL, and the tests must detect each one.
This showed that the first version of `test_ftw_zero` was too short to see a slow phase drift. It
was corrected, and all five faults are now caught.

## Characterisation

The RTL was simulated with table address widths of 5, 8, 10 and 12 bits, output widths of 8, 10,
12 and 14 bits, and three FTW cases.

**The table size sets the spurs.** With a 14-bit output, SFDR follows theory for every table size.
With an 8-bit output, rounding spurs take over at P = 12.

![SFDR against table size](results/sample/report_plots/sfdr_vs_p.png)

**The output width sets the noise, if the table is large enough.** With the original 32 entries, SNR
stays at 24.9 dB at every output width.

![SNR against output width](results/sample/report_plots/snr_vs_d.png)

**Spectrum of the original design** at 5.341 MHz, with phase truncation:

![Spectrum with phase truncation](results/sample/report_plots/spectrum_coherent_with_truncation.png)

All measurements are in [results/sample/metrics.csv](results/sample/metrics.csv).

## Setup

You need [Icarus Verilog](https://steveicarus.github.io/iverilog/) on the `PATH`, and Python.
GNU `make` is optional. Tested on Windows 11 with Icarus Verilog 12 and Python 3.12. Linux has not
been tested.

```
git clone https://github.com/Kaushal-reddy/dds-eval.git
cd dds-eval
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On Linux, activate with `source .venv/bin/activate`.

## Running

Run these from the top folder, in this order:

| Command | What it does |
|---|---|
| `pytest` | Tests of the model and the analysis code, no simulator |
| `python tb/run_tests.py` | Functional tests on the RTL |
| `python tb/fault_injection.py` | Checks that the functional tests detect known faults |
| `python -m analysis.sweep` | Characterisation sweep, writes `results/sweep/` |
| `python -m analysis.report` | Writes `results/report_<timestamp>.md` from the results above |

With `make`, `make` and `make faults` in `tb/` do the same as the second and third command. Each
command takes less than a minute on a desktop PC.

`python tb/run_tests.py test_functional --waves` also saves waveforms in `tb/sim_build/`.

## Repo layout

| Folder | Contents |
|---|---|
| `rtl/` | The core under test |
| `tb/` | cocotb tests, driver, runner, fault injection and the original core for comparison |
| `model/` | Golden model and design settings |
| `analysis/` | Spectrum analysis, sweep, plots and report |
| `configs/` | Design properties, test stimulus and sweep settings |
| `tests/` | pytest tests of the Python code |
| `docs/` | Interface description, test plan, issues and RTL changes |
| `results/sample/` | One committed report with plots and metrics |

## Source of the RTL

The core is `rtl/nco.v` from
[dds-signal-engine](https://github.com/Kaushal-reddy/dds-signal-engine), commit `073bf8e`.

In this repo the fixed widths became parameters, and the typed-in sine table became a calculated
one, so that the widths can be swept. At the original widths the changed core equals the original
on 100,000 clocks with random stimulus. Details are in [rtl_changes.md](docs/rtl_changes.md).

## Issues found

| ID | Issue | Status |
|---|---|---|
| OBS-1 | Sine table entries were up to 3 LSB too high, giving a third harmonic at -39.7 dBc | Fixed in the source repo |
| OBS-2 | The output register has no reset, so the output is unknown until the first clock edge | Open |

Details are in [issues.md](docs/issues.md).

## What would change on hardware

- DAC non-linearity would add harmonics, and clock jitter would add noise. Neither is in these
  results.
- The DAC holds each sample for a clock period, so the output level falls with frequency (sinc
  roll-off), by 3.9 dB at Nyquist.
- A reconstruction filter would be needed to remove images above Nyquist.
- The output would be measured with a spectrum analyser or scope FFT. An integrated logic analyser
  (ILA) could capture the digital output, with a coherent record length as used here.
- The calculated table is meant for simulation. Synthesis has not been checked.

## Next steps

- Measure the core on a KV260 with a DAC.
- Add phase dithering, to turn truncation spurs into noise.
- Use a quarter-wave table, to get a larger table in the same memory.
- Add Taylor-series correction, to use the truncated phase bits without a larger table.
