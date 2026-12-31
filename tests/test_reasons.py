"""The log says why there is no connection, in the words that all of xlinx uses."""

from __future__ import annotations

import errno
import socket
import ssl
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import get_args
from unittest.mock import MagicMock

import paho.mqtt.client as mqtt
import pytest

from xlinx.fx.mqtt import manager as managers
from xlinx.fx.mqtt.manager import MQTTManager
from xlinx.fx.mqtt.reasons import HELLO, answered, unanswered, unreachable
from xlinx.fx.mqtt.settings import MqttSettings
from xlinx.fx.mqtt.troubles import SENTENCES, Trouble


@contextmanager
def _answering(answer: bytes) -> Iterator[tuple[int, list[bytes]]]:
    """Something at a port that says this, whatever it is asked."""
    heard: list[bytes] = []
    with socket.create_server(("127.0.0.1", 0)) as server:

        def _serve() -> None:
            while True:
                try:
                    caller, _ = server.accept()
                except OSError:
                    return
                with caller:
                    heard.append(caller.recv(1000))
                    caller.sendall(answer)

        threading.Thread(target=_serve, daemon=True).start()
        yield server.getsockname()[1], heard


def _bad_certificate(code: int) -> ssl.SSLCertVerificationError:
    error = ssl.SSLCertVerificationError(1, "certificate verify failed")
    error.verify_code = code
    return error


@pytest.mark.unit
def test_each_trouble_has_a_sentence_and_what_helps() -> None:
    assert set(SENTENCES) == set(get_args(Trouble))
    assert all(title and help_ for title, help_ in SENTENCES.values())


@pytest.mark.unit
@pytest.mark.parametrize(
    ("error", "trouble"),
    [
        (socket.gaierror(8, "not known"), "name.unknown"),
        (ConnectionRefusedError(errno.ECONNREFUSED, "no"), "network.refused"),
        (TimeoutError("timed out"), "network.silent"),
        (OSError(errno.EHOSTUNREACH, "no route"), "network.no_route"),
        (OSError(errno.EMFILE, "too many files"), "network.unknown"),
        (ValueError("Invalid host."), "address.missing"),
        (_bad_certificate(10), "tls.expired"),
        (_bad_certificate(18), "tls.unknown_issuer"),
        (_bad_certificate(62), "tls.wrong_name"),
        (_bad_certificate(7), "tls.other"),
    ],
)
def test_what_an_error_means(error: Exception, trouble: Trouble) -> None:
    said = unreachable(error, "broker.test", 1, use_tls=True, use_websockets=False)
    assert said == trouble


@pytest.mark.unit
def test_a_port_that_does_not_encrypt_is_asked_without_a_login() -> None:
    cut = ssl.SSLError(1, "record layer failure")
    with _answering(b"\x20\x02\x00\x05") as (port, heard):
        said = unreachable(cut, "127.0.0.1", port, use_tls=True, use_websockets=False)
    assert (said, heard) == ("tls.not_spoken", [HELLO])
    with _answering(b"HTTP/1.1 404 Not Found\r\n\r\n") as (port, _):
        said = unreachable(cut, "127.0.0.1", port, use_tls=True, use_websockets=True)
        other = unreachable(cut, "127.0.0.1", port, use_tls=True, use_websockets=False)
        web = mqtt.WebsocketConnectionError("WebSocket handshake error")
        no_ws = unreachable(web, "127.0.0.1", port, use_tls=False, use_websockets=True)
    assert (said, other, no_ws) == (
        "tls.not_spoken",
        "tls.other",
        "websocket.not_offered",
    )


@pytest.mark.unit
def test_what_the_broker_answers() -> None:
    assert answered(5, has_login=True) == "login.refused"
    assert answered(5, has_login=False) == "login.needed"
    assert answered(3, has_login=True) == "broker.unavailable"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("answer", "code", "trouble"),
    [
        (b"HTTP/1.1 400 Bad Request\r\n\r\n", 7, "broker.not_mqtt"),
        (b"", 7, "broker.closed"),
        (b"", mqtt.MQTT_ERR_KEEPALIVE, "broker.silent"),
    ],
)
def test_a_sign_in_that_gets_no_answer(
    answer: bytes, code: int, trouble: Trouble
) -> None:
    with _answering(answer) as (port, _):
        said = unanswered(code, "127.0.0.1", port, use_tls=False, use_websockets=False)
    assert said == trouble


@pytest.fixture
def said(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    log = MagicMock()
    monkeypatch.setattr(managers, "logger", log)
    return log.error


def _manager(monkeypatch: pytest.MonkeyPatch) -> MQTTManager:
    manager = MQTTManager(
        MqttSettings(host="broker.test", username="ann", password="s3cret")
    )
    monkeypatch.setattr(manager, "_schedule_reconnect", MagicMock())
    return manager


@pytest.mark.unit
def test_a_reason_is_said_once_and_again_after_a_connection(
    monkeypatch: pytest.MonkeyPatch, said: MagicMock
) -> None:
    manager = _manager(monkeypatch)
    client = MagicMock(spec=mqtt.Client)
    for _ in range(3):
        manager._on_connect(client, None, {}, 3)
        manager._on_disconnect(client, None, 3)
    assert manager.trouble == "broker.unavailable"
    said.assert_called_once()
    assert SENTENCES["broker.unavailable"][1] in said.call_args.args
    assert "s3cret" not in str(said.call_args) and "ann" not in said.call_args.args
    manager._on_connect(client, None, {}, 0)
    assert manager.trouble is None
    manager._on_disconnect(client, None, mqtt.MQTT_ERR_KEEPALIVE)
    assert manager.trouble == "lost.silent"


@pytest.mark.unit
def test_every_topic_that_is_not_allowed_is_named(
    monkeypatch: pytest.MonkeyPatch, said: MagicMock
) -> None:
    manager = _manager(monkeypatch)
    client = MagicMock(spec=mqtt.Client)
    client.subscribe.side_effect = [(0, 1), (0, 2), (0, 3)]
    for topic in ("x/a", "x/b", "x/c"):
        assert manager._ask_for(client, topic, 1) == 0
    for number, granted in ((1, 128), (2, 1), (3, 128)):
        manager._on_subscribe(client, None, number, (granted,))
    assert [call.args[2] for call in said.call_args_list] == ["x/a", "x/c"]
    assert manager.trouble == "rights.read"
