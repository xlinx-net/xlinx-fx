from __future__ import annotations

import json
import queue
import threading

from xlinx.fx.logging import get_logger

from .manager import MQTTManager
from .models import MqttPublish

logger = get_logger(tag="mqtt")


class MQTTService(threading.Thread):
    """Background thread that drains a queue of :class:`MqttPublish` messages.

    This cleanly separates business logic from MQTT I/O.
    """

    def __init__(
        self,
        outbound_queue: queue.Queue[MqttPublish],
        mqtt_manager: MQTTManager,
        *,
        name: str = "MQTTService",
    ) -> None:
        super().__init__(name=name, daemon=True)
        self.outbound_queue = outbound_queue
        self.mqtt_manager = mqtt_manager
        self._stop_event = threading.Event()

    def run(self) -> None:  # pragma: no cover - thin orchestration
        logger.info("MQTT service started")

        while not self._stop_event.is_set():
            try:
                msg = self.outbound_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                payload = (
                    json.dumps(msg.payload)
                    if isinstance(msg.payload, dict)
                    else msg.payload
                )
                self.mqtt_manager.publish(
                    topic=msg.topic,
                    payload=payload,
                    retain=msg.retain,
                    qos=msg.qos,
                )
            except Exception:
                logger.exception("Failed to publish MQTT message to %s", msg.topic)
            finally:
                self.outbound_queue.task_done()

        logger.info("MQTT service stopped")

    def stop(self) -> None:
        """Signal the service to stop."""

        self._stop_event.set()
