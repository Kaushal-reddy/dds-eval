# RTL source and changes

## Source

- Repo: https://github.com/Kaushal-reddy/dds-signal-engine
- Commit under evaluation: `073bf8eea7824bf5ab3953371eaa075bd103bd00`
- Date copied: 2026-12-21

| Source file | Copied to | Note |
|---|---|---|
| `rtl/nco.v` | `rtl/nco.v` | Design under test, with the changes listed below |
| `rtl/nco.v` | `tb/reference/nco_original.v` | Unchanged except for the module name `nco_original` |
| `sim/nco_tb.v` | not copied | Original visual testbench, not part of the design |

There are no memory init files or vendor IP in the source repo.

## History

| Source commit | Change | Reason |
|---|---|---|
| `f06efc5` | First version copied | Starting point of the evaluation |
| `073bf8e` | 24 sine table entries corrected | OBS-1 in `issues.md`, fixed in the source repo |

## Changes made only in this repo

The owner approved these changes on 2026-12-21. They are not in the source repo.

| Change | Reason |
|---|---|
| Parameters `N` = 16, `P` = 5 and `D` = 8 replace the hard-coded widths | Needed to sweep table size and output width |
| Table calculated in an `initial` block with `$sin` replaces the 32-entry `case` | A typed-in table cannot follow `P` and `D` |

The table entries are `round(2^(D-1) + (2^(D-1) - 3) * sin(2*pi*k / 2^P))`. At the defaults this
is the original `round(128 + 125*sin(2*pi*k/32))`. The peak stays 3 codes below 2^(D-1) at
every width.

**Check that the behaviour is unchanged:** `tb/test_equivalence.py` runs the changed and original
cores side by side at the default widths. Output and phase are equal on 100,000 clocks with
random tuning word changes and resets, and every table entry is used. The functional tests and
fault injection also give the same results as before the change.

**Limit:** the calculated table is meant for simulation. Synthesis has not been checked.
