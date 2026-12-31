"""A login that the broker refuses isn't tried again at once: it may count the tries."""

from __future__ import annotations

from unittest.mock import MagicMock

import paho.mqtt.client as mqtt
import pytest

from xlinx.fx.mqtt.manager import REFUSED_WAIT_S, USUAL_WAIT_S, MQTTManager
from xlinx.fx.mqtt.settings import MqttSettings


def _manager(monkeypatch: pytest.MonkeyPatch) -> tuple[MQTTManager, MagicMock]:
    manager = MQTTManager(MqttSettings(host="broker.test"))
    scheduled = MagicMock()
    monkeypatch.setattr(manager, "_schedule_reconnect", scheduled)
    return manager, scheduled


@pytest.mark.unit
@pytest.mark.parametrize("answer", [4, 5])
def test_only_the_client_itself_tries_again_and_late(
    answer: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager, scheduled = _manager(monkeypatch)
    client = MagicMock(spec=mqtt.Client)
    manager._on_connect(client, None, {}, answer)
    manager._on_disconnect(client, None, answer)
    client.reconnect_delay_set.assert_called_once_with(REFUSED_WAIT_S, REFUSED_WAIT_S)
    scheduled.assert_not_called()


@pytest.mark.unit
def test_once_it_is_let_in_a_lost_connection_is_opened_again_soon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, scheduled = _manager(monkeypatch)
    client = MagicMock(spec=mqtt.Client)
    manager._on_connect(client, None, {}, 5)
    manager._on_connect(client, None, {}, 0)
    manager._on_disconnect(client, None, 7)
    client.reconnect_delay_set.assert_called_with(*USUAL_WAIT_S)
    scheduled.assert_called_once()


@pytest.mark.unit
def test_a_broker_that_is_busy_is_asked_again_soon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager, scheduled = _manager(monkeypatch)
    client = MagicMock(spec=mqtt.Client)
    manager._on_connect(client, None, {}, mqtt.CONNACK_REFUSED_SERVER_UNAVAILABLE)
    manager._on_disconnect(client, None, 3)
    scheduled.assert_called_once()
