# mqtt-air-node

A DIY air-quality node is four steps: sample, pack JSON, publish MQTT, then Home Assistant sensors on that topic. This repo is that path without the board.

The video ([How to Make Your Own Air Quality Sensor](https://www.youtube.com/watch?v=AuWQobj5qaU)) wires an ESP32 to PM2.5, CO2, and BME280 and publishes into Home Assistant. Swap the hardware for `fixture.json` and you can still read and run the same path in a few minutes.

## The four primitives

1. **Sample.** `sample()` loads a `Reading`: PM2.5 µg/m³, CO2 ppm, temperature °C, humidity %. On a board this is I2C. Here it is `fixture.json`.
2. **Pack.** `pack()` turns that reading into one JSON object. One message, four keys.
3. **Publish.** `publish()` sends that payload to `home/air/node1` on a local broker. Set `MQTT_TOPIC` to use a different topic.
4. **Home Assistant.** `homeassistant.yaml` is four MQTT sensors. Each one subscribes to the same topic and pulls one key with `value_json`.

`air_node.py` is the whole publisher. Read it top to bottom.

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 -m pytest
```

`python3 -m pytest` starts a mock MQTT broker, publishes the fixture, and checks the topic plus payload. That is the verify step. You do not need Mosquitto installed for tests.

To publish into the broker Home Assistant already uses:

```bash
MQTT_HOST=127.0.0.1 MQTT_PORT=1883 python air_node.py
```

The process prints the topic and payload, then exits. Point `MQTT_HOST` at the broker HA is connected to.

## Point Home Assistant at the topic

1. Enable the MQTT integration and connect it to the same broker.
2. Merge the `sensor:` list from `homeassistant.yaml` into `configuration.yaml` under `mqtt:`. If `mqtt:` already exists, copy only the four sensor entries.
3. Keep `state_topic` in sync with `MQTT_TOPIC`. The default is `home/air/node1`.
4. Reload YAML or restart Home Assistant.

Each HA sensor is `value_template: "{{ value_json.<key> }}"` on that one topic. After a publish you should see PM2.5 12.4, CO2 842, 21.6 °C, 47% humidity.

## Fixture

```json
{
  "pm25": 12.4,
  "co2": 842,
  "temperature": 21.6,
  "humidity": 47.0
}
```

Indoor-ish numbers. A bit of PM2.5, occupied-room CO2, comfortable temp and humidity. Replace `sample()` with real sensors when you have the hardware. Leave `pack()` and `publish()` alone.
