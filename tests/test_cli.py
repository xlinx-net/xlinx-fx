from __future__ import annotations

import pytest
from click.testing import CliRunner

from xlinx.fx.service import cli as cli_module


@pytest.fixture
def levels(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    asked: list[str] = []
    monkeypatch.setattr(
        cli_module, "install", lambda service, level: asked.append(level)
    )
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    return asked


@pytest.mark.unit
def test_run_is_what_happens_if_nothing_else_is_said(levels: list[str]) -> None:
    cli = cli_module.create_service_cli("lamp2mqtt")
    ran: list[str] = []
    cli.command("run")(lambda: ran.append("run"))
    cli.command("discover")(lambda: ran.append("discover"))

    assert CliRunner().invoke(cli, []).exit_code == 0
    assert CliRunner().invoke(cli, ["--log-level", "debug", "discover"]).exit_code == 0
    assert ran == ["run", "discover"]
    assert levels == ["INFO", "DEBUG"]


@pytest.mark.unit
def test_a_default_that_is_not_there_is_an_error(levels: list[str]) -> None:
    result = CliRunner().invoke(cli_module.create_service_cli("lamp2mqtt"), [])
    assert result.exit_code == 2
    assert "Default command 'run' is not defined" in result.output


@pytest.mark.unit
def test_a_level_that_nobody_knows() -> None:
    with pytest.raises(ValueError, match="Unsupported"):
        cli_module.create_service_cli("lamp2mqtt", default_log_level="loud")
