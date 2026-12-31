# xlinx-fx

What a small Python service needs around its own work. It is the part that
xlinx and a few services that bring a device to MQTT have in common, and
it needs nothing of xlinx.

| Import | What it has |
|---|---|
| `xlinx.fx.logging` | One call for readable logs in a terminal and JSON elsewhere |
| `xlinx.fx.mqtt` | Settings, a connection that comes back by itself and says why it can't, and a queue for what goes out |
| `xlinx.fx.homeassistant` | Topics and payloads for Home Assistant's MQTT discovery |
| `xlinx.fx.events` | Events, processors that are switched on in a YAML file, and a dispatcher that gives each of them every event |
| `xlinx.fx.service` | A command line with `run` as its default, commands, and the queues between the parts |

```python
from xlinx.fx.logging import get_logger
from xlinx.fx.mqtt import MQTTManager, MqttSettings
from xlinx.fx.service.cli import create_service_cli

cli = create_service_cli("lamp2mqtt")
logger = get_logger("lamp")


@cli.command()
def run() -> None:
    mqtt = MQTTManager(MqttSettings(host="broker.local", topic_prefix="lamp"))
    mqtt.start()
    try:
        mqtt.publish("lamp/state", "on", retain=True)
        logger.info("The lamp is on")
    finally:
        mqtt.stop()
```

`stop()` sends what is still under way and says that the service is offline. Without it, a
program that ends right after `publish()` can lose the message.

`topic_prefix` is `printed` if you don't say another. That is an old name, kept because topics
in use depend on it.

## Work on it

```sh
uv sync
uv run pytest
uv run ruff check
uv run basedpyright --level error src
uv build
```

## Licence

Apache 2.0, see [LICENSE](LICENSE).
