from __future__ import annotations


def build_discovery_topic(
    *, domain: str, object_id: str, discovery_prefix: str = "homeassistant"
) -> str:
    """Build a Home Assistant discovery config topic."""

    return f"{discovery_prefix}/{domain}/{object_id}/config"
