from __future__ import annotations

import threading
import time
from collections.abc import Callable, Sequence
from typing import Any

import paho.mqtt.client as mqtt

from xlinx.fx.logging import get_logger

from .reasons import answered, unanswered, unreachable
from .settings import MqttSettings
from .troubles import SENTENCES, Trouble

logger = get_logger(tag="mqtt")


MessageCallback = Callable[[mqtt.Client, Any, mqtt.MQTTMessage], None]


# How long to wait for the broker when stopping
GOODBYE_S = 2.0

# The broker's answers to a login that it doesn't take: 4 and 5
REFUSED = (
    mqtt.CONNACK_REFUSED_BAD_USERNAME_PASSWORD,
    mqtt.CONNACK_REFUSED_NOT_AUTHORIZED,
)
# It says so again until somebody changes something, and may shut out an account
# after so many tries
REFUSED_WAIT_S = 300
# paho's own
USUAL_WAIT_S = (1, 120)
# The broker's answer to a subscription that it doesn't allow
NOT_ALLOWED = 128


class MQTTManager:
    """Resilient MQTT connection manager for a service.

    It depends only on :class:`MqttSettings`.
    """

    def __init__(self, settings: MqttSettings) -> None:
        self.settings = settings
        self._client: mqtt.Client | None = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._reconnect_thread: threading.Thread | None = None
        self._is_refused = False
        # Why there is no connection, or what is wrong with it; None if all is well
        self.trouble: Trouble | None = None
        # Whether the broker answered the sign-in, with a yes or a no
        self._is_answered = False
        self._asked: dict[int, str] = {}
        self._asked_lock = threading.Lock()
        # Optional message callbacks for inbound MQTT messages. Most
        # services only publish, but some (like xlinx) also need to
        # consume commands over MQTT. Supports multiple callbacks.
        self._message_callbacks: list[MessageCallback] = []
        self._subscriptions: list[tuple[str, int]] = []
        self._birth_released = not settings.defer_birth
        self._before_birth: tuple[tuple[str, str], ...] = ()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Create client and connect if enabled."""

        if not self.settings.enabled:
            logger.info("Disabled in settings; not starting client")
            return

        with self._lock:
            if self._client is not None:
                return

            self._client = self._create_client()

        if not self._connect_with_backoff(initial=True):
            # The broker may only become reachable later, such as over a VPN
            self._schedule_reconnect()

    def stop(self) -> None:
        """Disconnect and stop network loop.

        Also publishes an explicit offline status message before disconnecting
        so that the status topic reflects graceful shutdowns, not just
        unexpected failures handled by the MQTT will/LWT.
        """

        self._stop_event.set()

        with self._lock:
            client = self._client
            self._client = None

        if client is None:
            return

        # Publish an explicit death/offline message on graceful shutdown.
        # This uses the same topic and payload as the birth/LWT configuration
        # so that dashboards see a consistent status signal.
        if self.settings.birth_will_enabled:
            status_topic = (
                self.settings.birth_will_topic or f"{self.settings.topic_prefix}/status"
            )
            try:
                info = client.publish(
                    status_topic,
                    payload=self.settings.death_payload,
                    qos=1,
                    retain=True,
                )
                try:
                    # Ensure the message is sent before we stop the loop. A broker
                    # that goes away just now never confirms it.
                    info.wait_for_publish(timeout=GOODBYE_S)
                except Exception:  # noqa: BLE001
                    logger.debug(
                        "Error waiting for death message publish to %s", status_topic
                    )
                if info.rc == mqtt.MQTT_ERR_SUCCESS and info.is_published():
                    logger.info("published death message to %s", status_topic)
                else:
                    logger.warning("death message to %s not confirmed", status_topic)
            except Exception:
                logger.exception("failed to publish death message to %s", status_topic)

        try:
            client.loop_stop()
        except Exception:
            logger.exception("Error stopping loop")

        try:
            client.disconnect()
        except Exception:
            logger.exception("Error disconnecting client")

    # ------------------------------------------------------------------
    # Publishing
    # ------------------------------------------------------------------

    def publish(
        self, topic: str, payload: str | bytes, *, qos: int = 0, retain: bool = False
    ) -> None:
        """Best-effort publish. Logs failures but does not raise."""

        with self._lock:
            client = self._client

        if client is None:
            logger.debug("Publish requested but client is not connected")
            return

        try:
            result = client.publish(
                topic=topic, payload=payload, qos=qos, retain=retain
            )
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                logger.warning("Publish to %s failed with rc=%s", topic, result.rc)
        except Exception:
            logger.exception("Exception while publishing to %s", topic)

    # ------------------------------------------------------------------
    # Subscriptions (optional)
    # ------------------------------------------------------------------

    def publish_birth(self, before: Sequence[tuple[str, str]] = ()) -> None:
        """Publish the birth message now and on every later reconnect.

        ``before``: retained messages, as topic and payload, that go out ahead of it
        each time. Whoever saw the will has forgotten what they say.
        """
        self._before_birth = tuple(before)
        self._birth_released = True
        for topic, payload in self._before_birth:
            self.publish(topic, payload, qos=1, retain=True)
        if not self.settings.birth_will_enabled:
            return
        status_topic = (
            self.settings.birth_will_topic or f"{self.settings.topic_prefix}/status"
        )
        self.publish(status_topic, self.settings.birth_payload, qos=1, retain=True)

    def subscribe(self, topic: str, qos: int = 0, *, persist: bool = True) -> None:
        """Subscribe to a topic filter.

        This is a thin wrapper around ``client.subscribe`` and is only used by
        services that need inbound command handling. It is safe to call after
        :meth:`start` has been invoked.
        """

        if persist:
            self._subscriptions.append((topic, qos))

        with self._lock:
            client = self._client

        if client is None:
            logger.debug("Subscribe requested but client is not connected")
            return

        try:
            result = self._ask_for(client, topic, qos)
            if result != mqtt.MQTT_ERR_SUCCESS:
                logger.warning("Subscribe to %s failed with rc=%s", topic, result)
        except Exception:
            logger.exception("Exception while subscribing to %s", topic)

    def set_message_callback(self, callback: MessageCallback | None) -> None:
        """Register a callback for inbound MQTT messages.

        This clears any existing callbacks and sets a single callback.
        For registering multiple callbacks, use :meth:`add_message_callback`.
        """
        self._message_callbacks.clear()
        if callback is not None:
            self._message_callbacks.append(callback)

        with self._lock:
            client = self._client

        if client is not None:
            client.on_message = self._on_message

    def add_message_callback(self, callback: MessageCallback) -> None:
        """Add a callback for inbound MQTT messages.

        Multiple callbacks can be registered; all will be invoked for each
        incoming message. This is useful when sharing an MQTT connection
        between multiple components (e.g., driver + mirror app).
        """
        self._message_callbacks.append(callback)

        with self._lock:
            client = self._client

        if client is not None:
            client.on_message = self._on_message

    def remove_message_callback(self, callback: MessageCallback) -> None:
        """Remove a previously registered message callback."""
        try:
            self._message_callbacks.remove(callback)
        except ValueError:
            pass  # Callback wasn't in the list

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _create_client(self) -> mqtt.Client:
        """Configure paho-mqtt client from settings."""

        transport = "websockets" if self.settings.use_websockets else "tcp"
        client_id = self.settings.client_id or f"printed-{int(time.time() * 1000):x}"

        client = mqtt.Client(client_id=client_id, transport=transport)

        if self.settings.username:
            client.username_pw_set(self.settings.username, self.settings.password or "")

        if self.settings.use_tls:
            client.tls_set(
                ca_certs=self.settings.tls_ca_file or None,
                certfile=self.settings.tls_cert_file or None,
                keyfile=self.settings.tls_key_file or None,
            )
            client.tls_insecure_set(self.settings.tls_insecure)

        if self.settings.birth_will_enabled:
            status_topic = (
                self.settings.birth_will_topic or f"{self.settings.topic_prefix}/status"
            )
            client.will_set(
                status_topic,
                payload=self.settings.will_payload or self.settings.death_payload,
                qos=1,
                retain=True,
            )

        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_subscribe = self._on_subscribe

        # Inbound messages are optional; only configured when
        # callbacks are registered.
        if self._message_callbacks:
            client.on_message = self._on_message

        return client

    def _connect_with_backoff(self, *, initial: bool = False) -> bool:
        """Attempt connection with exponential backoff; False if all attempts failed.

        Logs the target host/port/transport before attempting connects,
        without ever including credentials in the log output.
        """

        transport = "websockets" if self.settings.use_websockets else "tcp"
        logger.info(
            "mqtt-connecting",
            host=self.settings.host,
            port=self.settings.port,
            transport=transport,
            use_tls=self.settings.use_tls,
        )

        delays = [0.0, 1.0, 2.0, 5.0, 10.0, 30.0]
        for attempt, delay in enumerate(delays, start=1):
            if self._stop_event.wait(delay):
                return True

            with self._lock:
                client = self._client

            # The client also reconnects by itself; don't cut that connection
            if client is None or client.is_connected():
                return True

            try:
                _ = client.connect(
                    self.settings.host, self.settings.port, self.settings.keepalive
                )
                _ = client.loop_start()
                logger.info(
                    "Reached %s:%s (attempt %s), signing in",
                    self.settings.host,
                    self.settings.port,
                    attempt,
                )
                return True
            except Exception as exc:  # noqa: BLE001
                logger.debug("Connection attempt %s failed: %s", attempt, exc)
                self._say(
                    unreachable(
                        exc,
                        self.settings.host,
                        self.settings.port,
                        use_tls=self.settings.use_tls,
                        use_websockets=self.settings.use_websockets,
                    )
                )

        if self.trouble:
            logger.warning("Still no connection: %s", SENTENCES[self.trouble][0])
        return False

    def _say(self, trouble: Trouble, about: str | None = None) -> None:
        """Once for each reason, not once for each try."""
        if trouble == self.trouble:
            return
        self.trouble = trouble
        title, helps = SENTENCES[trouble]
        logger.error(
            "%s (%s, %s). %s",
            title,
            about or f"{self.settings.host}:{self.settings.port}",
            trouble,
            helps,
        )

    def _ask_for(self, client: mqtt.Client, topic: str, qos: int) -> int:
        # The answer names only the number of the question, and may come at once
        with self._asked_lock:
            result, number = client.subscribe(topic, qos=qos)
            if number is not None:
                self._asked[number] = topic
        return result

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: dict[str, Any],
        reason_code: mqtt.ReasonCodes | int,
        properties: Any | None = None,
    ) -> None:
        """Handle successful or failed connection callbacks."""

        if isinstance(reason_code, int):
            rc = reason_code
        else:
            rc = reason_code.value

        self._is_answered = True
        if rc == mqtt.MQTT_ERR_SUCCESS:
            logger.info("Connected to %s:%s", self.settings.host, self.settings.port)
            self.trouble = None
            with self._asked_lock:
                self._asked.clear()
            if self._is_refused:
                self._is_refused = False
                client.reconnect_delay_set(*USUAL_WAIT_S)

            # Re-subscribe to any persisted subscriptions.
            for topic, qos in list(self._subscriptions):
                try:
                    res = self._ask_for(client, topic, qos)
                    if res != mqtt.MQTT_ERR_SUCCESS:
                        logger.warning(
                            "Resubscribe to %s failed with rc=%s", topic, res
                        )
                except Exception:
                    logger.exception("Exception while resubscribing to %s", topic)

            if self.settings.birth_will_enabled and self._birth_released:
                status_topic = (
                    self.settings.birth_will_topic
                    or f"{self.settings.topic_prefix}/status"
                )
                try:
                    for topic, payload in self._before_birth:
                        _ = client.publish(topic, payload, qos=1, retain=True)
                    _ = client.publish(
                        status_topic,
                        payload=self.settings.birth_payload,
                        qos=1,
                        retain=True,
                    )
                    logger.info("published birth message to %s", status_topic)
                except Exception:
                    logger.exception(
                        "failed to publish birth message to %s", status_topic
                    )
        else:
            self._say(answered(rc, has_login=bool(self.settings.username)))
            if rc in REFUSED:
                self._is_refused = True
                client.reconnect_delay_set(REFUSED_WAIT_S, REFUSED_WAIT_S)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        reason_code: mqtt.ReasonCodes | int,
        properties: Any | None = None,
    ) -> None:
        """Handle disconnects, scheduling reconnects when appropriate."""

        if isinstance(reason_code, int):
            rc = reason_code
        else:
            rc = reason_code.value

        was_answered, self._is_answered = self._is_answered, False
        if self._stop_event.is_set():
            logger.info("disconnected (stop requested), rc=%s", rc)
            return

        if self._is_refused:
            # The client's own loop tries again after the wait it was given
            logger.warning("The next try is in %s s", REFUSED_WAIT_S)
            return

        logger.debug("disconnected (rc=%s); scheduling reconnect", rc)
        if not was_answered:
            self._say(
                unanswered(
                    rc,
                    self.settings.host,
                    self.settings.port,
                    use_tls=self.settings.use_tls,
                    use_websockets=self.settings.use_websockets,
                )
            )
        elif self.trouble in (None, "rights.read"):
            is_silent = rc == mqtt.MQTT_ERR_KEEPALIVE
            self._say("lost.silent" if is_silent else "lost.closed")
        self._schedule_reconnect()

    def _on_subscribe(
        self,
        client: mqtt.Client,
        userdata: Any,
        mid: int,
        granted: tuple[int, ...],
        properties: Any | None = None,
    ) -> None:
        """A broker keeps quiet about a topic that it doesn't allow, but for this."""

        with self._asked_lock:
            topic = self._asked.pop(mid, None)
        if any(qos >= NOT_ALLOWED for qos in granted):
            self.trouble = None  # each topic is said
            self._say("rights.read", topic)

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        msg: mqtt.MQTTMessage,
    ) -> None:
        """Dispatch inbound messages to all registered callbacks."""

        for callback in list(self._message_callbacks):
            try:
                callback(client, userdata, msg)
            except Exception:
                logger.exception("Error in message callback for topic %s", msg.topic)

    def _schedule_reconnect(self) -> None:
        if self._reconnect_thread and self._reconnect_thread.is_alive():
            return

        def _worker() -> None:
            while not self._stop_event.wait(2.0):
                if self._connect_with_backoff():
                    return

        self._reconnect_thread = threading.Thread(
            target=_worker, name="MQTTReconnect", daemon=True
        )
        self._reconnect_thread.start()
