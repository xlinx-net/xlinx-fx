"""Stopping ends, whatever the broker does meanwhile."""

import threading
from unittest.mock import MagicMock

import paho.mqtt.client as mqtt

from xlinx.fx.mqtt.manager import MQTTManager
from xlinx.fx.mqtt.settings import MqttSettings


def test_stops_when_the_broker_never_confirms_the_goodbye() -> None:
    manager = MQTTManager(MqttSettings(enabled=True, host="127.0.0.1"))
    client = MagicMock(spec=mqtt.Client)
    # Sent, and the broker went away before it could answer
    client.publish.return_value = mqtt.MQTTMessageInfo(1)
    manager._client = client
    stopping = threading.Thread(target=manager.stop, daemon=True)
    stopping.start()
    stopping.join(timeout=5)
    assert not stopping.is_alive()
    client.loop_stop.assert_called_once()
    client.disconnect.assert_called_once()
