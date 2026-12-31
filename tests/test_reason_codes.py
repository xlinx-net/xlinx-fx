"""MQTT 5 gives reasons as objects, MQTT 3 as numbers. Both are understood."""

from __future__ import annotations

import paho.mqtt.client as paho
import pytest
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode

from xlinx.fx.mqtt import MQTTManager, MqttSettings


@pytest.mark.unit
@pytest.mark.parametrize("reason", [0, ReasonCode(PacketTypes.CONNACK, "Success")])
def test_an_accepted_connection_is_seen(reason: int | ReasonCode) -> None:
    manager = MQTTManager(MqttSettings(birth_will_enabled=False))
    manager._is_answered = False
    manager._on_connect(paho.Client(paho.CallbackAPIVersion.VERSION2), None, {}, reason)
    assert manager._is_answered
    assert manager.trouble is None
