"""The manager keeps trying until the broker can be reached."""

from __future__ import annotations

import threading

import pytest

from xlinx.fx.mqtt.manager import MQTTManager
from xlinx.fx.mqtt.settings import MqttSettings


class _Client:
    """Stands in for paho's client; refuses the first connections."""

    def __init__(self, refusals: int, *, connected: bool = False) -> None:
        self.refusals = refusals
        self.attempts = 0
        self.connected = connected
        self.reached = threading.Event()

    def is_connected(self) -> bool:
        return self.connected

    def connect(self, _host: str, _port: int, _keepalive: int) -> None:
        self.attempts += 1
        if self.attempts <= self.refusals:
            raise OSError("no route")

    def loop_start(self) -> None:
        self.connected = True
        self.reached.set()


class _NoWait(threading.Event):
    """An event whose waits end at once, so that the test needs no time."""

    def wait(self, timeout: float | None = None) -> bool:
        return super().wait(0 if timeout is not None else None)


def _manager(client: _Client, monkeypatch: pytest.MonkeyPatch) -> MQTTManager:
    manager = MQTTManager(MqttSettings(host="broker.test"))
    monkeypatch.setattr(manager, "_create_client", lambda: client)
    monkeypatch.setattr(manager, "_stop_event", _NoWait())
    return manager


@pytest.mark.unit
def test_start_goes_on_trying_after_the_first_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _Client(refusals=20)
    _manager(client, monkeypatch).start()
    assert client.reached.wait(5)
    assert client.attempts == 21


@pytest.mark.unit
def test_a_connection_that_is_back_is_left_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _Client(refusals=0, connected=True)
    _manager(client, monkeypatch).start()
    assert client.attempts == 0
