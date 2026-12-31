from xlinx.fx.mqtt import MQTTManager, MqttSettings


def _will_payload(settings: MqttSettings) -> bytes:
    client = MQTTManager(settings)._create_client()
    return client._will_payload  # paho keeps the configured will here


def test_will_defaults_to_death_payload() -> None:
    settings = MqttSettings(birth_will_topic="t/availability")
    assert _will_payload(settings) == b"offline"


def test_will_payload_overrides_last_will_only() -> None:
    settings = MqttSettings(birth_will_topic="t/availability", will_payload="lost")
    assert _will_payload(settings) == b"lost"
    assert settings.death_payload == "offline"


class _FakeClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, object]] = []

    def subscribe(self, topic: str, qos: int = 0) -> tuple[int, int]:
        return (0, 1)

    def publish(
        self, topic: str, payload: object = None, qos: int = 0, retain: bool = False
    ) -> object:
        self.published.append((topic, payload))
        return type("R", (), {"rc": 0})()


def test_deferred_birth_waits_for_publish_birth_then_follows_reconnects() -> None:
    settings = MqttSettings(birth_will_topic="t/availability", defer_birth=True)
    manager = MQTTManager(settings)
    client = _FakeClient()
    manager._client = client  # type: ignore[assignment]
    manager._on_connect(client, None, {}, 0)  # type: ignore[arg-type]
    assert client.published == []
    manager.publish_birth()
    assert client.published == [("t/availability", "online")]
    manager._on_connect(client, None, {}, 0)  # type: ignore[arg-type]
    assert client.published[-1] == ("t/availability", "online")


def test_what_goes_before_the_birth_goes_before_it_each_time() -> None:
    # Whoever saw the will has forgotten it
    settings = MqttSettings(birth_will_topic="t/availability", defer_birth=True)
    manager = MQTTManager(settings)
    client = _FakeClient()
    manager._client = client  # type: ignore[assignment]
    both = [("t/web", "{}"), ("t/availability", "online")]
    manager.publish_birth([("t/web", "{}")])
    assert client.published == both
    manager._on_connect(client, None, {}, 0)  # type: ignore[arg-type]
    assert client.published == both * 2
