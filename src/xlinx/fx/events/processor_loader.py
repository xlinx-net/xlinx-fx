from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML

from .processor_base import EventProcessor
from .processor_registry import (
    BaseProcessorSettings,
    get_processor_class,
    get_processor_settings_class,
    list_registered_processors,
)


@dataclass(slots=True)
class ProcessorConfig:
    """Resolved configuration for a single processor instance."""

    processor_type: str
    settings: BaseProcessorSettings
    processor_class: type[EventProcessor[BaseProcessorSettings]]

    def create_instance(
        self,
        *,
        event_queue,
        outbound_queue,
        command_queue,
        name: str | None = None,
        **extra_kwargs: Any,
    ) -> EventProcessor[BaseProcessorSettings]:
        """Instantiate the processor with shared queues and extra kwargs."""

        kwargs: dict[str, Any] = {
            "settings": self.settings,
            "event_queue": event_queue,
            "outbound_queue": outbound_queue,
            "command_queue": command_queue,
            "name": name or self.processor_type,
        }
        kwargs.update(extra_kwargs)
        return self.processor_class(**kwargs)  # type: ignore[arg-type]


def _load_yaml(path: Path) -> Any:
    yaml = YAML()
    data = path.read_text(encoding="utf-8")
    return yaml.load(data) if data.strip() else {}


def load_processor_configs_from_yaml(
    yaml_path: Path,
    *,
    processors_key: str = "processors",
) -> list[ProcessorConfig]:
    """Load processor configs from a YAML file.

    The YAML is expected to contain a mapping with a list under ``processors_key``,
    where each item has at least a ``type`` field.
    """

    root = _load_yaml(yaml_path) or {}
    items = root.get(processors_key) or []

    configs: list[ProcessorConfig] = []

    for index, raw in enumerate(items):
        if not isinstance(raw, dict):
            continue

        processor_type = raw.get("type")
        if not isinstance(processor_type, str):
            continue

        settings_cls = get_processor_settings_class(processor_type)
        if settings_cls is None:
            continue

        try:
            settings = settings_cls(**raw)
        except Exception:  # noqa: BLE001, S112
            # Let the caller decide how to log/handle this; we just skip.
            continue

        if not settings.enabled:
            continue

        processor_cls = get_processor_class(processor_type)
        if processor_cls is None:
            continue

        configs.append(
            ProcessorConfig(
                processor_type=processor_type,
                settings=settings,
                processor_class=processor_cls,
            )
        )

    return configs


def load_processor_configs_from_env() -> list[ProcessorConfig]:
    """Load processor configs from environment variables only.

    One instance is created per registered processor type.
    """

    configs: list[ProcessorConfig] = []

    for meta in list_registered_processors():
        settings_cls = meta.settings_class

        try:
            settings = settings_cls()
        except Exception:  # noqa: BLE001, S112
            # As above: what can't be read is left out.
            continue

        if not settings.enabled:
            continue

        configs.append(
            ProcessorConfig(
                processor_type=meta.processor_type,
                settings=settings,
                processor_class=meta.processor_class,
            )
        )

    return configs
