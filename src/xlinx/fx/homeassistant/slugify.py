from __future__ import annotations

import re

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify_for_ha(value: str) -> str:
    """Convert an arbitrary string into a Home Assistant-friendly slug."""

    value = value.lower()
    value = _SLUG_RE.sub("_", value)
    return value.strip("_")
