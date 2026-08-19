import json
import socket
import threading
from pathlib import Path
from typing import Self

import pytest

from air_node import TOPIC, Reading, pack, publish, sample

FIXTURE = Path(__file__).resolve().parent / "fixture.json"
HA_SNIPPET = Path(__file__).resolve().parent / "homeassistant.yaml"


def _recvall(conn: socket.socket, n: int) -> bytes | None:
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


def _read_packet(conn: socket.socket) -> tuple[int, bytes] | None:
    header = _recvall(conn, 1)
    if not header:
        return None
    remaining = 0
    multiplier = 1
    while True:
        encoded = _recvall(conn, 1)
        if not encoded:
            return None
        remaining += (encoded[0] & 127) * multiplier
        if encoded[0] & 128 == 0:
            break
        multiplier *= 128
        if multiplier > 128**3:
            return None
    body = b"" if remaining == 0 else _recvall(conn, remaining)
    if remaining and body is None:
        return None
    return header[0], body or b""


class MockBroker:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []
        self._sock = socket.socket()
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(1)
        self.port = self._sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._sock.close()
        self._thread.join(timeout=2)

    def _run(self) -> None:
        self._sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn: socket.socket) -> None:
        conn.settimeout(2)
        try:
            while not self._stop.is_set():
                packet = _read_packet(conn)
                if packet is None:
                    return
                kind, body = packet
                packet_type = kind & 0xF0
                if packet_type == 0x10:
                    conn.sendall(b"\x20\x02\x00\x00")
                elif packet_type == 0x30:
                    topic, payload, packet_id = _parse_publish(kind, body)
                    self.messages.append((topic, payload))
                    if packet_id is not None:
                        conn.sendall(b"\x40\x02" + packet_id.to_bytes(2, "big"))
                elif packet_type == 0xC0:
                    conn.sendall(b"\xd0\x00")
                elif packet_type == 0xE0:
                    return
        except (TimeoutError, OSError):
            return
        finally:
            conn.close()


def _parse_publish(kind: int, body: bytes) -> tuple[str, str, int | None]:
    qos = (kind >> 1) & 0x03
    topic_len = int.from_bytes(body[0:2], "big")
    topic = body[2 : 2 + topic_len].decode("utf-8")
    idx = 2 + topic_len
    packet_id = None
    if qos > 0:
        packet_id = int.from_bytes(body[idx : idx + 2], "big")
        idx += 2
    payload = body[idx:].decode("utf-8")
    return topic, payload, packet_id


def test_sample_loads_fixture() -> None:
    reading = sample(FIXTURE)
    assert reading == Reading(pm25=12.4, co2=842, temperature=21.6, humidity=47.0)


def test_sample_rejects_incomplete_fixture(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text('{"pm25": 1, "co2": 400, "temperature": 20}')
    with pytest.raises(ValueError, match="humidity"):
        sample(path)


def test_pack_is_one_json_object() -> None:
    payload = pack(sample(FIXTURE))
    assert payload == '{"pm25":12.4,"co2":842,"temperature":21.6,"humidity":47.0}'
    assert json.loads(payload) == {
        "pm25": 12.4,
        "co2": 842,
        "temperature": 21.6,
        "humidity": 47.0,
    }


def test_publish_fixture_to_broker() -> None:
    payload = pack(sample(FIXTURE))
    with MockBroker() as broker:
        publish(payload, host="127.0.0.1", port=broker.port)
        assert broker.messages == [(TOPIC, payload)]


def test_ha_snippet_consumes_the_same_topic_and_keys() -> None:
    yaml = HA_SNIPPET.read_text()
    payload = json.loads(pack(sample(FIXTURE)))
    assert f"state_topic: {TOPIC}" in yaml
    for key in payload:
        assert f"value_json.{key}" in yaml
