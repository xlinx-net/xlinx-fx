from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:
    from .processor_base import EventProcessor


class BaseProcessorSettings(BaseSettings):
    """Base settings for all processors.

    Each processor should extend this and define their own settings with a
    custom ``env_prefix`` via :class:`SettingsConfigDict`.
    """

    model_config = SettingsConfigDict(extra="ignore")

    enabled: bool = Field(
        default=True,
        description="Whether this processor is enabled",
    )
    id: str | None = Field(
        default=None,
        description="Optional unique identifier for this processor instance",
    )


class ProcessorMeta(BaseModel):
    """Metadata about a registered processor."""

    processor_type: str
    processor_class: (
        Any  # Change from type annotation to Any to avoid forward ref issues
    )
    settings_class: type[BaseProcessorSettings]
    description: str | None = None


_PROCESSOR_REGISTRY: dict[str, ProcessorMeta] = {}


def register_processor[
    TSettings: BaseProcessorSettings,
](
    *,
    processor_type: str,
    settings_class: type[TSettings],
    description: str | None = None,
):
    """Decorator to register a processor with its settings class.

    Usage::

        @register_processor(
            processor_type="my_processor",
            settings_class=MyProcessorSettings,
            description="Processes my events",
        )
        class MyProcessorService(EventProcessor[MyProcessorSettings]):
            ...
    """

    def decorator(
        cls: type[EventProcessor[TSettings]],
    ) -> type[EventProcessor[TSettings]]:
        if processor_type in _PROCESSOR_REGISTRY:
            existing = _PROCESSOR_REGISTRY[processor_type].processor_class.__name__
            msg = (
                f"Processor type '{processor_type}' is already registered by {existing}"
            )
            raise ValueError(msg)

        _PROCESSOR_REGISTRY[processor_type] = ProcessorMeta(
            processor_type=processor_type,
            processor_class=cls,
            settings_class=settings_class,
            description=description,
        )

        # Store type info on the class for introspection.
        setattr(cls, "PROCESSOR_TYPE", processor_type)  # noqa: B010
        setattr(cls, "SETTINGS_CLASS", settings_class)  # noqa: B010

        return cls

    return decorator


def get_processor_class(
    processor_type: str,
) -> Any | None:
    """Get processor class by type string."""

    meta = _PROCESSOR_REGISTRY.get(processor_type)
    return meta.processor_class if meta else None


def get_processor_settings_class(
    processor_type: str,
) -> type[BaseProcessorSettings] | None:
    """Get settings class for a processor type."""

    meta = _PROCESSOR_REGISTRY.get(processor_type)
    return meta.settings_class if meta else None


def list_registered_processors() -> list[ProcessorMeta]:
    """Return a list of all registered processors."""

    return list(_PROCESSOR_REGISTRY.values())


def get_processor_meta(processor_type: str) -> ProcessorMeta | None:
    """Get full metadata for a processor type."""

    return _PROCESSOR_REGISTRY.get(processor_type)
