"""The level can be a name or one of logging's numbers."""

from __future__ import annotations

import subprocess
import sys

import pytest


@pytest.mark.unit
@pytest.mark.parametrize(
    ("given", "level"),
    [
        ("10", 10),
        ("0", 0),
        ("None", 20),
        ("''", 20),
        ("'debug'", 10),
        ("'WARNING'", 30),
        ("'no such level'", 20),
    ],
)
def test_the_level_is_a_name_or_a_number(given: str, level: int) -> None:
    # In a program of its own: the setup is done once for a whole program.
    program = (
        "import logging, xlinx.fx.logging as x\n"
        f"x.install('test', level={given})\n"
        "print(logging.getLogger().level)"
    )
    run = subprocess.run(
        [sys.executable, "-c", program],
        capture_output=True,
        text=True,
        check=True,
    )
    assert int(run.stdout) == level
