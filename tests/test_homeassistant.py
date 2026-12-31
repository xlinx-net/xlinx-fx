from __future__ import annotations

import pytest

from xlinx.fx.homeassistant import (
    HADiscoveryDevice,
    HADiscoveryEntity,
    build_discovery_topic,
    slugify_for_ha,
)


@pytest.mark.unit
def test_where_a_thing_is_announced() -> None:
    object_id = slugify_for_ha("Kitchen scale (new)!")
    assert object_id == "kitchen_scale_new"
    topic = build_discovery_topic(domain="sensor", object_id=object_id)
    assert topic == "homeassistant/sensor/kitchen_scale_new/config"


@pytest.mark.unit
def test_only_what_is_known_is_said() -> None:
    entity = HADiscoveryEntity(
        name="Weight",
        state_topic="scale/weight",
        device=HADiscoveryDevice(identifiers=["scale"], name="Scale"),
        extra={"state_class": "measurement"},
    )
    assert entity.as_payload() == {
        "name": "Weight",
        "state_topic": "scale/weight",
        "device": {"identifiers": ["scale"], "name": "Scale"},
        "state_class": "measurement",
    }
