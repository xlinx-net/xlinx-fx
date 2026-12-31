"""One package with types of its own, under a name that others may share."""

from __future__ import annotations

from pathlib import Path

import pytest

import xlinx.fx


@pytest.mark.unit
def test_it_is_a_package_with_types() -> None:
    assert xlinx.fx.__file__ is not None
    assert Path(xlinx.fx.__file__).with_name("py.typed").is_file()


@pytest.mark.unit
def test_xlinx_itself_belongs_to_nobody() -> None:
    # One file there, and the other packages under xlinx can't be imported any more.
    shared = Path(__file__).parents[1] / "src" / "xlinx"
    ours = {found.name for found in shared.iterdir()} - {"__pycache__", ".DS_Store"}
    assert ours == {"fx"}
