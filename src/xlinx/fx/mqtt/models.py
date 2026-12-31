from __future__ import annotations

from typing import Any

from pydantic import BaseModel

JsonObject = dict[str, Any]
MqttPayload = JsonObject | str


class MqttMessage[TPayload](BaseModel):
    """Generic MQTT message with typed payload."""

    topic: str
    payload: TPayload
    retain: bool = False
    qos: int = 0


# Standard publish message that services put into the outbound queue
# Payload is either a JSON-like mapping or a raw string.
MqttPublish = MqttMessage[MqttPayload]
