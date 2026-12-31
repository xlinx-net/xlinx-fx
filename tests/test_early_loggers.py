"""A logger made while modules load looks like all others."""

from __future__ import annotations

import subprocess
import sys

import pytest

_PROGRAM = """
import xlinx.fx.logging
early = xlinx.fx.logging.get_logger(tag="mqtt")
xlinx.fx.logging.install("test", json_logs=False)
late = xlinx.fx.logging.get_logger(tag="mqtt")
early.info("connected", port=1883)
late.info("connected", port=1883)
"""


@pytest.mark.unit
def test_a_logger_made_before_the_setup_uses_its_format() -> None:
    run = subprocess.run(
        [sys.executable, "-c", _PROGRAM], capture_output=True, text=True, check=True
    )
    early, late = (run.stdout + run.stderr).splitlines()
    assert early == late
    assert early.startswith("mqtt")
    assert early.endswith("connected port=1883")
