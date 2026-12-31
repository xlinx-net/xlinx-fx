from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class MqttSettings(BaseSettings):
    """Generic MQTT connection settings for a service.

    Services can embed this model inside their own settings classes and
    control environment prefixes at the top level.
    """

    model_config = SettingsConfigDict(extra="ignore")

    enabled: bool = Field(default=True, description="Enable MQTT integration")
    host: str = Field(default="localhost")
    port: int = Field(default=1883)

    use_websockets: bool = False
    use_tls: bool = False

    username: str | None = None
    password: str | None = None

    client_id: str | None = None
    keepalive: int = 60

    tls_ca_file: str | None = None
    tls_cert_file: str | None = None
    tls_key_file: str | None = None
    tls_insecure: bool = False

    topic_prefix: str = Field(default="printed", description="Base topic prefix")

    birth_will_enabled: bool = True
    birth_will_topic: str | None = None
    birth_payload: str = "online"
    death_payload: str = "offline"
    # Payload for the broker-held last will only. When None, the last will
    # uses death_payload. Lets apps tell "connection lost" (will) apart from
    # "stopped on purpose" (death_payload published by stop()).
    will_payload: str | None = None
    # When True, the first connect publishes no birth message; the owner calls
    # MQTTManager.publish_birth() once it is ready (e.g. after subscribing).
    # Later reconnects publish the birth as usual, after resubscribing.
    defer_birth: bool = False
