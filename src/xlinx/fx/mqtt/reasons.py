"""Finds out why a broker can't be reached, or doesn't take a connection."""

from __future__ import annotations

import errno
import socket
import ssl

import paho.mqtt.client as mqtt

from .troubles import Trouble

# For each question to the broker's port
PATIENCE_S = 3.0

# What a broker says instead of yes, in MQTT 3.1.1
ANSWERS: dict[int, Trouble] = {
    1: "broker.version",
    2: "broker.client_id",
    3: "broker.unavailable",
    4: "login.refused",
    5: "login.refused",
}

# OpenSSL's numbers for what is wrong with a certificate
CERTIFICATES: dict[int, Trouble] = {
    9: "tls.not_yet_valid",
    10: "tls.expired",
    18: "tls.unknown_issuer",
    19: "tls.unknown_issuer",
    20: "tls.unknown_issuer",
    21: "tls.unknown_issuer",
    62: "tls.wrong_name",
    64: "tls.wrong_name",
}

NETWORK: dict[int, Trouble] = {
    errno.ENETDOWN: "network.offline",
    errno.ENETUNREACH: "network.no_route",
    errno.EHOSTUNREACH: "network.no_route",
    errno.EHOSTDOWN: "network.no_route",
}

# MQTT 3.1.1: CONNECT with a new session, no login and the id "xlinx-check"
HELLO = b"\x10\x17\x00\x04MQTT\x04\x02\x00\x0a\x00\x0bxlinx-check"
GOODBYE = b"\xe0\x00"
# Some brokers hang up on a request for anything but a WebSocket
# The key is no secret: every WebSocket sends one, and this one says "xlinx-check-xlin"
UPGRADE = (
    b"GET /mqtt HTTP/1.1\r\nHost: xlinx-check\r\nUpgrade: websocket\r\n"
    b"Connection: Upgrade\r\nSec-WebSocket-Key: eGxpbngtY2hlY2steGxpbg==\r\n"  # gitleaks:allow
    b"Sec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: mqtt\r\n\r\n"
)


def answered(code: int, *, has_login: bool) -> Trouble:
    """The broker's answer to the sign-in, other than yes."""
    trouble = ANSWERS.get(code, "broker.closed")
    return "login.needed" if trouble == "login.refused" and not has_login else trouble


def unanswered(
    code: int, host: str, port: int, *, use_tls: bool, use_websockets: bool
) -> Trouble:
    """The connection ended before the broker answered the sign-in."""
    if code == mqtt.MQTT_ERR_KEEPALIVE:
        return "broker.silent"
    if not use_tls and speaks_tls(host, port):
        return "tls.expected"
    is_plain = not use_tls and not use_websockets
    if is_plain and first_words(host, port, HELLO).startswith(b"HTTP"):
        return "broker.not_mqtt"
    return "broker.closed"


def unreachable(
    error: BaseException, host: str, port: int, *, use_tls: bool, use_websockets: bool
) -> Trouble:
    """What opening the connection failed with. It says no more than it knows."""
    match error:
        case ssl.SSLCertVerificationError():
            return CERTIFICATES.get(error.verify_code, "tls.other")
        case socket.gaierror():
            return "name.unknown"
        case ConnectionRefusedError():
            return "network.refused"
        case TimeoutError():
            return "network.silent"
        case ValueError():
            return "address.missing"
        case _:
            pass
    is_cut = isinstance(error, (ssl.SSLError, ConnectionError))
    if use_tls and is_cut and speaks_plainly(host, port, use_websockets=use_websockets):
        return "tls.not_spoken"
    if not use_tls and is_cut and speaks_tls(host, port):
        return "tls.expected"
    if isinstance(error, ssl.SSLError):
        return "tls.other"
    if isinstance(error, mqtt.WebsocketConnectionError):
        return "websocket.not_offered"
    if isinstance(error, ConnectionError):
        return "network.reset"
    code = error.errno if isinstance(error, OSError) else None
    return NETWORK.get(code or 0, "network.unknown")


def speaks_tls(host: str, port: int) -> bool:
    """Whether something encrypts there. Nothing is sent, so any certificate will do."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        with (
            socket.create_connection((host, port), PATIENCE_S) as plain,
            context.wrap_socket(plain, server_hostname=host),
        ):
            return True
    except OSError, ValueError:
        return False


def speaks_plainly(host: str, port: int, *, use_websockets: bool) -> bool:
    """Whether a broker answers there without encryption. It gets no login."""
    if use_websockets:
        return first_words(host, port, UPGRADE).startswith(b"HTTP")
    return first_words(host, port, HELLO).startswith(b"\x20\x02")


def first_words(host: str, port: int, ask: bytes) -> bytes:
    """What is said there to this, without encryption. Empty if nothing is."""
    try:
        with socket.create_connection((host, port), PATIENCE_S) as plain:
            plain.sendall(ask)
            words = plain.recv(4)
            if words.startswith(b"\x20\x02"):
                plain.sendall(GOODBYE)
            return words
    except OSError:
        return b""
