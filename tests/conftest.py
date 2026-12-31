from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _no_log_settings_of_the_shell(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LOG_LEVEL", "LOG_FORMAT", "LOG_JSON"):
        monkeypatch.delenv(name, raising=False)
