"""Sample a reading, pack it as JSON, publish it over MQTT."""

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import paho.mqtt.client as mqtt

FIXTURE_PATH = Path(__file__).resolve().parent / "fixture.json"
TOPIC = "home/air/node1"


@dataclass(frozen=True)
class Reading:
    pm25: float
    co2: int
    temperature: float
    humidity: float


def sample(path: Path | None = None) -> Reading:
    data = json.loads((path or FIXTURE_PATH).read_text())
    try:
        return Reading(
            pm25=float(data["pm25"]),
            co2=int(data["co2"]),
            temperature=float(data["temperature"]),
            humidity=float(data["humidity"]),
        )
    except KeyError as exc:
        raise ValueError(f"reading missing {exc.args[0]}") from exc


def pack(reading: Reading) -> str:
    return json.dumps(asdict(reading), separators=(",", ":"))


def publish(payload: str, *, host: str, port: int, topic: str = TOPIC) -> None:
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="air-node",
        protocol=mqtt.MQTTv311,
    )
    client.connect(host, port, keepalive=10)
    client.loop_start()
    try:
        info = client.publish(topic, payload.encode("utf-8"), qos=1)
        info.wait_for_publish(timeout=5)
        if not info.is_published():
            raise RuntimeError(f"publish to {topic} did not complete")
    finally:
        client.loop_stop()
        client.disconnect()


def main() -> int:
    host = os.environ.get("MQTT_HOST", "127.0.0.1")
    port = int(os.environ.get("MQTT_PORT", "1883"))
    topic = os.environ.get("MQTT_TOPIC", TOPIC)
    payload = pack(sample())
    publish(payload, host=host, port=port, topic=topic)
    print(f"{topic} {payload}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
