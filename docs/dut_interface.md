# DUT interface: `nco`

Source: `rtl/nco.v`, one module, no submodules. Behaviour marked "simulated" was checked
with a short Icarus Verilog run as well as by reading the code.

## Ports

| Port | Direction | Width | Meaning |
|---|---|---|---|
| `clk` | input | 1 | Clock, rising edge active |
| `rst` | input | 1 | Reset, active high |
| `tuning_word` | input | N | Frequency tuning word (FTW), added to the phase each clock |
| `sinewave_output` | output | D | Registered sine sample, unsigned |

There is no register or bus interface, phase offset input, clock enable or valid signal.

## Parameters

The original core has none. The copy in this repo adds `N`, `P` and `D` for the sweeps; see
`rtl_changes.md`. The defaults are the original widths, and the rest of this document describes
the core at those defaults.

| Quantity | Default | Where |
|---|---|---|
| Accumulator width N | 16 | `phase[N-1:0]` |
| LUT address width P | 5 | `phase_idx = phase[N-1:N-P]` |
| Truncated phase bits N-P | 11 | `phase[N-P-1:0]` |
| Output width D | 8 | `sinewave_output[D-1:0]` |

The original testbench uses a 50 MHz clock, giving a resolution of 50 MHz / 2^16 = 762.9 Hz.

## Lookup table

- Full-cycle table of 32 entries, calculated at time zero (a typed-in `case` statement in the
  original). There is no init file and no quarter-wave logic.
- Codes run from 3 to 253 with a mean of exactly 128.
- The values have exact half-wave and quarter-wave symmetry.
- Each entry k is `round(128 + 125*sin(2*pi*k/32))`. The first version evaluated did not
  match this; see OBS-1 in `issues.md`.

## Output format

Unsigned offset binary, mid-scale 128. Signed value = code - 128, range -125 to +125.

## Reset (simulated)

- `phase` has an asynchronous reset to 0.
- `sinewave_output` has no reset. It is unknown (`x`) until the first rising clock edge.
  With `rst` held high, one clock edge brings it to 128.
- On a reset during operation, `phase` clears immediately, but the output holds its last
  value until the next rising edge.

## Latency (simulated)

| Path | Rising edges |
|---|---|
| `tuning_word` to `phase` | 1 |
| `phase` to `sinewave_output` | 1 |
| `tuning_word` to `sinewave_output` | 2 |

After edge n, `sinewave_output` = LUT[top 5 bits of the phase held before edge n].

## Effect on the test plan

| Planned test | Status | Reason |
|---|---|---|
| `test_register_access` | skip | No register interface |
| `test_phase_offset` | skip | No phase offset input |
| All others | supported | |
