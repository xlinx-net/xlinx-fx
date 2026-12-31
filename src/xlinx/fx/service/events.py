from __future__ import annotations

from xlinx.fx.events import BaseEvent


class ServiceEvent(BaseEvent):
    """Base class for all events on the service event bus.

    Domain-specific services should subclass this (or BaseEvent directly)
    for their concrete events. This class mainly exists as a semantic
    alias so type hints can distinguish "service events" from other
    uses of BaseEvent.
    """
