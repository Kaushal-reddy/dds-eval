"""Captures output samples for the characterisation sweep.

Started by analysis/sweep.py, which passes the path of a JSON job file in the
environment variable DDS_SWEEP_JOB.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import cocotb
import numpy as np

from dds_driver import DDSDriver
from model.dds_model import DDSModel
from model.dut_config import DutConfig


@cocotb.test()
async def test_capture(dut: Any) -> None:
    """Capture every FTW case, check it against the model and save the samples."""
    job = json.loads(Path(os.environ["DDS_SWEEP_JOB"]).read_text(encoding="utf-8"))
    config = DutConfig(**job["config"])
    assert len(dut.phase) == config.n_acc
    assert len(dut.phase_idx) == config.p_phase
    assert len(dut.sinewave_output) == config.d_out

    driver = DDSDriver(dut, config)
    await driver.start(0)
    for capture in job["captures"]:
        ftw, n_samples = capture["ftw"], capture["n_samples"]
        driver.set_ftw(ftw)
        driver.set_reset(True)
        await driver.next_sample_point()
        driver.set_reset(False)
        samples = np.array(await driver.capture(n_samples))
        mismatches = np.flatnonzero(samples != DDSModel.from_config(config).run(ftw, n_samples))
        assert mismatches.size == 0, f"{capture['file']}: model mismatch at {mismatches[0]}"
        np.save(capture["file"], samples.astype(np.uint16))
