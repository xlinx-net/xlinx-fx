from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class BaseEvent(BaseModel):
    """Base class for all events of a service.

    Service-specific events should subclass this and at minimum provide a
    more specific ``type`` literal.
    """

    type: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    model_config = {
        "extra": "ignore",
    }
