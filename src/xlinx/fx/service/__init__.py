from .commands import Command, CommandRequest, CommandResult
from .events import ServiceEvent
from .queues import (
    ServiceEventQueue,
    ServiceOutboundQueue,
    create_event_queue,
    create_outbound_queue,
)

"""Higher-level primitives for services that speak MQTT.

This package sits on top of:
- xlinx.fx.events (BaseEvent, EventProcessor, registry, loader)
- xlinx.fx.mqtt (MqttSettings, MqttPublish, MQTTManager, MQTTService)
- xlinx.fx.homeassistant (HA discovery helpers)

and provides a small, opinionated layer that standardizes the core
concepts of such a service: events, outbound MQTT messages,
commands, and the queues that connect them.
"""

__all__ = [
    "Command",
    "CommandRequest",
    "CommandResult",
    "ServiceEvent",
    "ServiceEventQueue",
    "ServiceOutboundQueue",
    "create_event_queue",
    "create_outbound_queue",
]
