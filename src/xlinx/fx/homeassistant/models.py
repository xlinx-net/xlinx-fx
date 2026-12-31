from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HADiscoveryDevice(BaseModel):
    """Minimal Home Assistant discovery device description."""

    identifiers: list[str] = Field(default_factory=list)
    name: str
    model: str | None = None
    manufacturer: str | None = None
    via_device: str | None = None


class HADiscoveryEntity(BaseModel):
    """Generic discovery entity payload shared across entity types."""

    name: str
    state_topic: str | None = None
    json_attributes_topic: str | None = None
    device_class: str | None = None
    unit_of_measurement: str | None = None
    payload_on: str | None = None
    payload_off: str | None = None
    value_template: str | None = None
    device: HADiscoveryDevice | None = None
    unique_id: str | None = None

    # Allows arbitrary extra keys for HA-specific fields
    extra: dict[str, Any] = Field(default_factory=dict)

    def as_payload(self) -> dict[str, Any]:
        """Render this entity as a dict suitable for JSON encoding."""

        data: dict[str, Any] = {
            "name": self.name,
        }
        if self.state_topic is not None:
            data["state_topic"] = self.state_topic
        if self.json_attributes_topic is not None:
            data["json_attributes_topic"] = self.json_attributes_topic
        if self.device_class is not None:
            data["device_class"] = self.device_class
        if self.unit_of_measurement is not None:
            data["unit_of_measurement"] = self.unit_of_measurement
        if self.payload_on is not None:
            data["payload_on"] = self.payload_on
        if self.payload_off is not None:
            data["payload_off"] = self.payload_off
        if self.value_template is not None:
            data["value_template"] = self.value_template
        if self.unique_id is not None:
            data["unique_id"] = self.unique_id
        if self.device is not None:
            data["device"] = self.device.model_dump(mode="json", exclude_none=True)

        data.update(self.extra)
        return data
