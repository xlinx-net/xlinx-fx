from __future__ import annotations

import queue

from xlinx.fx.events.queues import create_event_queue as _core_create_event_queue
from xlinx.fx.mqtt import MqttPublish

from .events import ServiceEvent

type ServiceEventQueue[TEvent: ServiceEvent] = queue.Queue[TEvent]
type ServiceOutboundQueue = queue.Queue[MqttPublish]


def create_event_queue[TEvent: ServiceEvent](
    *,
    maxsize: int = 100,
) -> ServiceEventQueue[TEvent]:
    """Create an event queue for service events.

    This is a thin wrapper around xlinx.fx.events.queues.create_event_queue
    that narrows the type to ServiceEvent.
    """

    # Type checker will infer TEvent; at runtime this is just a queue.Queue.
    return _core_create_event_queue(maxsize=maxsize)


def create_outbound_queue(*, maxsize: int = 100) -> ServiceOutboundQueue:
    """Create a queue for outbound MQTT publish messages."""

    return queue.Queue(maxsize=maxsize)
