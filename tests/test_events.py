"""Every processor gets every event, and is switched on in a YAML file."""

from __future__ import annotations

import queue
from pathlib import Path

import pytest
from pydantic_settings import SettingsConfigDict

from xlinx.fx.events import (
    BaseEvent,
    BaseProcessorSettings,
    EventDispatcher,
    EventProcessor,
)
from xlinx.fx.events.processor_loader import load_processor_configs_from_yaml
from xlinx.fx.events.processor_registry import register_processor


class LampSettings(BaseProcessorSettings):
    model_config = SettingsConfigDict(env_prefix="TEST_LAMP_", extra="ignore")

    color: str = "white"


@register_processor(processor_type="test_lamp", settings_class=LampSettings)
class Lamp(EventProcessor[LampSettings]):
    def should_process(self, event: BaseEvent) -> bool:
        return event.type == "pressed"

    def process(self, event: BaseEvent) -> None:
        self.seen = event


@pytest.mark.unit
def test_each_subscriber_gets_each_event_that_it_asked_for() -> None:
    source: queue.Queue[BaseEvent] = queue.Queue()
    dispatcher = EventDispatcher(source)
    everything = dispatcher.subscribe("everything")
    presses = dispatcher.subscribe("presses", filter=lambda e: e.type == "pressed")
    dispatcher.start()
    try:
        source.put(BaseEvent(type="turned"))
        source.put(BaseEvent(type="pressed"))
        source.join()
    finally:
        dispatcher.stop()
        dispatcher.join()
    assert [everything.get_nowait().type for _ in range(2)] == ["turned", "pressed"]
    assert presses.get_nowait().type == "pressed"
    assert presses.empty()


@pytest.mark.unit
def test_a_name_is_subscribed_once() -> None:
    dispatcher = EventDispatcher(queue.Queue())
    dispatcher.subscribe("one")
    with pytest.raises(ValueError, match="already exists"):
        dispatcher.subscribe("one")


@pytest.mark.unit
def test_processors_come_from_a_file(tmp_path: Path) -> None:
    file = tmp_path / "service.yaml"
    file.write_text(
        "processors:\n"
        "  - {type: test_lamp, color: red}\n"
        "  - {type: test_lamp, enabled: false}\n"
        "  - {type: nobody_knows_this}\n",
        encoding="utf-8",
    )
    (only,) = load_processor_configs_from_yaml(file)
    lamp = only.create_instance(
        event_queue=queue.Queue(), outbound_queue=None, command_queue=None
    )
    assert isinstance(lamp, Lamp)
    assert lamp.settings.color == "red"
    assert lamp.name == "test_lamp"
