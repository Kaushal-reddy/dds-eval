# Functional test plan

Design under test: `nco` in `rtl/nco.v`, described in `dut_interface.md`. All tests run in
RTL simulation (Icarus Verilog, cocotb). Written before the tests were implemented; results were
added afterwards.

This plan covers whether the core works as designed. Signal quality (SFDR, SNR, spurs) is
covered by the characterisation sweeps.

## Common conditions

- Clock 50 MHz. N = 16, P = 5, D = 8, read from `configs/dut.yaml`.
- Inputs change and outputs are read on the falling clock edge, half a period from the
  active edge.
- "Model" means `model/dds_model.py`. Its sine table comes from the formula, not from the RTL.
- "Matches the model" means exact equality of `sinewave_output` on every sample. On failure
  the test reports the first mismatch index with the expected and actual values.
- Each test starts its own clock and applies reset, so tests do not depend on each other.

## Summary

| ID | Test | Purpose | Result |
|---|---|---|---|
| FT-01 | `test_reset` | Known state after reset | PASS |
| FT-02 | `test_register_access` | FTW and phase write/read-back | skipped |
| FT-03 | `test_matches_model` | Sample-exact behaviour | PASS |
| FT-04 | `test_output_frequency` | Frequency formula | PASS |
| FT-05 | `test_ftw_zero` | Constant output at FTW = 0 | PASS |
| FT-06 | `test_nyquist` | Behaviour at FTW = 2^(N-1) | PASS |
| FT-07 | `test_max_ftw` | Accumulator wrap at FTW = 2^N - 1 | PASS |
| FT-08 | `test_ftw_change_on_the_fly` | Phase-continuous frequency change | PASS |
| FT-09 | `test_phase_offset` | Phase offset input | skipped |
| FT-10 | `test_reset_mid_run` | Reset during operation | PASS |

Results are from RTL simulation of source commit `073bf8e` on 2026-12-21. Stimulus values are in
`configs/functional.yaml`. Run the tests with `make` in `tb/`.

FT-04 measurements, with an FFT bin width of 6104 Hz:

| FTW | Expected (Hz) | Measured peak (Hz) |
|---|---|---|
| 2048 | 1562500 | 1562500 |
| 6554 | 5000305 | 4998779 |
| 20011 | 15267181 | 15264893 |

## Tests

### FT-01 `test_reset`

- **Stimulus:** apply reset between clock edges with a non-zero FTW, then hold it for several
  clock edges.
- **Pass criteria:**
  - `phase` is 0 before the next rising edge, because its reset is asynchronous.
  - After one rising edge with reset high, `sinewave_output` is 128.
  - Both values hold for as long as reset is high, although FTW is non-zero.
- **Note:** the output register has no reset (OBS-2), so the output is not checked before the
  first rising edge.

### FT-02 `test_register_access` (skipped)

The core has no register or bus interface. FTW is a direct input port.

### FT-03 `test_matches_model`

- **Stimulus:** for each FTW, reset and then capture 4096 samples. FTWs:

| FTW | Output frequency | Reason |
|---|---|---|
| 1 | 763 Hz | Smallest step |
| 2048 | 1.5625 MHz | One table entry per clock, truncated bits all zero |
| 6554 | 5.0003 MHz | Truncated bits non-zero |
| 20011 | 15.267 MHz | Odd FTW, few samples per cycle |
| 32767 | 24.999 MHz | Just below Nyquist |

- **Pass criteria:** every sample matches the model.
- **Note:** 4096 samples at FTW = 1 reach only the first two table entries. FTW = 2048 covers
  the whole table, and FT-07 covers a full cycle in steps of one.

### FT-04 `test_output_frequency`

- **Stimulus:** for FTW = 2048, 6554 and 20011, reset and capture 8192 samples.
- **Pass criteria:** the largest FFT peak, excluding DC, is within one bin (6.1 kHz) of
  `FTW * f_clk / 2^N`.
- **Note:** the expected value comes from the formula, so this check does not use the model.

### FT-05 `test_ftw_zero`

- **Stimulus:**
  - (a) reset, then FTW = 0 for 4096 clocks.
  - (b) reset, FTW = 2^(N-2) for one clock to reach a quarter cycle, then FTW = 0 for 4096
    clocks.
- **Pass criteria:** the phase and output are constant. The output is 128 in (a). In (b) it is
  253 once the two-edge latency has passed.
- **Revision:** the first version ran for 1000 clocks and checked only the output. Fault
  injection showed that it missed a phase drift of 1 per clock, because the output does not
  change until the phase has moved by up to 2^(N-P) = 2048.

### FT-06 `test_nyquist`

- **Stimulus:** FTW = 32768 for 1000 clocks, starting from:
  - (a) phase 0, straight after reset.
  - (b) a quarter cycle, set with one clock at FTW = 2^(N-2).
- **Pass criteria:**
  - (a) constant 128. The phase alternates between 0 and half a cycle, and the sine is zero at
    both. This is correct sampling behaviour, not a fault.
  - (b) after the latency, the output alternates 253, 3, 253, 3.

### FT-07 `test_max_ftw`

- **Stimulus:** FTW = 65535 for 2^16 clocks after reset, then the same with FTW = 1.
- **Pass criteria:**
  - The phase goes down by 1 modulo 2^16 on every clock, with no error at the wrap.
  - The output matches the model.
  - The output is the FTW = 1 sequence in reverse time order. Adding 2^N - 1 is the same as
    subtracting 1, so the output frequency aliases to `f_clk / 2^N` (763 Hz).

### FT-08 `test_ftw_change_on_the_fly`

- **Stimulus:** without reset, switch FTW through 2048, 6554, 20011 and 1, with 500 clocks at
  each.
- **Pass criteria:**
  - On every clock the phase advances by exactly the FTW applied at that edge, so there is no
    phase jump or restart at a switch.
  - The output matches the model through every switch, including the two-edge latency.

### FT-09 `test_phase_offset` (skipped)

The core has no phase offset input. None was added, to keep the design as written.

### FT-10 `test_reset_mid_run`

- **Stimulus:** run at FTW = 6554 until the output is away from mid-scale, assert reset between
  clock edges, hold it for several edges, then release it.
- **Pass criteria:**
  - `phase` goes to 0 before the next rising edge.
  - `sinewave_output` holds its last value until the next rising edge, then becomes 128. This
    is the documented behaviour of a register without reset (OBS-2), so it is not a failure.
  - After release, the output matches a newly reset model for 1000 samples.

## Checking the tests themselves

A test that cannot fail proves nothing. Each fault below is put into a temporary copy of the
RTL, never into `rtl/`, and the listed tests must fail.

| Fault | Must be caught by |
|---|---|
| Accumulator adds FTW + 1 | FT-03, FT-05, FT-08 |
| One table entry wrong by 1 LSB | FT-03, FT-07 |
| Accumulator one bit too narrow | FT-04, FT-06, FT-07 |
| Phase reset removed | FT-01, FT-10 |
| Extra output register (one more clock of latency) | FT-03, FT-08 |

Result: all five faults are caught by every test listed for them. Run it with `make faults` in
`tb/`.

## RTL change check

`tb/test_equivalence.py` compares the parameterised core with the original core at the default
widths. It runs with the functional tests. Result: PASS on 100,000 clocks. See `rtl_changes.md`.

## If a test fails

The failure is recorded in `issues.md` with the test ID and the expected and actual values. The
RTL is not changed until the owner has agreed to the fix.
