# Indoor Plant Growth Monitor — Sensor Data Collection System

A production-ready, Raspberry Pi 4–based sensor data collection system for
monitoring indoor plant growth environments. Reads **temperature**, **humidity**,
**light intensity**, and **soil moisture** every 5 minutes, stores readings in
SQLite, and optionally forwards them to a remote REST API.

---

## Table of Contents

1. [Recommended Sensors](#1-recommended-sensors)
2. [Wiring Guide](#2-wiring-guide)
3. [Project Structure](#3-project-structure)
4. [Installation](#4-installation)
5. [Configuration](#5-configuration)
6. [Running the Monitor](#6-running-the-monitor)
7. [Python Sensor Modules](#7-python-sensor-modules)
8. [JSON Output Format](#8-json-output-format)
9. [Data Storage](#9-data-storage)
10. [Running as a System Service](#10-running-as-a-system-service)
11. [Tests](#11-tests)

---

## 1. Recommended Sensors

### DHT22 — Temperature & Humidity

| Attribute         | Value                                  |
|-------------------|----------------------------------------|
| **Measures**      | Temperature + Relative Humidity        |
| **Range (Temp)**  | -40°C to +80°C  (±0.5°C accuracy)     |
| **Range (Hum)**   | 0–100% RH  (±2–5% accuracy)           |
| **Protocol**      | Single-wire digital                    |
| **Voltage**       | 3.3V – 5V                              |
| **Sampling rate** | Max 1 reading per 2 seconds            |
| **Why DHT22?**    | Higher accuracy than DHT11; wide temp range; well-supported by Python libraries |

**Required:** 10 kΩ pull-up resistor between DATA and VCC.

---

### BH1750FVI — Light Intensity

| Attribute         | Value                                  |
|-------------------|----------------------------------------|
| **Measures**      | Ambient light (lux)                    |
| **Range**         | 1–65,535 lux  (±20% accuracy)         |
| **Protocol**      | I²C (address 0x23 or 0x5C)           |
| **Voltage**       | 3.3V                                   |
| **Resolution**    | 1 lux (high-res mode)                 |
| **Why BH1750?**   | Digital I²C output (no ADC needed); high dynamic range; low cost; very stable readings |

---

### Capacitive Soil Moisture Sensor v1.2 + MCP3008 ADC

| Attribute          | Value                                  |
|--------------------|----------------------------------------|
| **Measures**       | Volumetric soil moisture (analog)      |
| **Output**         | Analog voltage 0–3.3V                  |
| **ADC**            | MCP3008 10-bit SPI (converts analog → digital) |
| **Resolution**     | 10-bit (1024 steps, ~0.1% per step)   |
| **Voltage**        | 3.3V                                   |
| **Why capacitive?**| No metal electrodes in soil → **no corrosion** over time; accurate; long-lasting. Superior to resistive sensors which degrade within weeks |

---

## 2. Wiring Guide

See **[wiring_guide.md](wiring_guide.md)** for full diagrams and a pin-by-pin table.

Quick reference:

```
Sensor          Interface   Key Pi Pins
──────────────────────────────────────────────────────────────
DHT22           1-wire      Data → GPIO 4 (Pin 7) + 10kΩ pull-up
BH1750          I²C         SDA → GPIO 2 (Pin 3),  SCL → GPIO 3 (Pin 5)
MCP3008 ADC     SPI         MOSI→GPIO10, MISO→GPIO9, CLK→GPIO11, CE0→GPIO8
Soil Sensor     Analog→ADC  AOUT → MCP3008 CH0
All sensors     Power       VCC → 3.3V (Pin 1),  GND → any GND pin
```

Enable I²C and SPI before first use:
```bash
sudo raspi-config
# Interface Options → I2C  → Enable
# Interface Options → SPI  → Enable
sudo reboot
```

---

## 3. Project Structure

```
plant_monitor/
├── main.py                    # Entry point — CLI + scheduling loop
├── collector.py               # Orchestrates sensors → JSON → storage
├── sensors/
│   ├── __init__.py
│   ├── dht22_sensor.py        # Temperature & humidity reader
│   ├── bh1750_sensor.py       # Light intensity reader (I²C)
│   └── soil_moisture_sensor.py# Soil moisture reader (SPI + MCP3008)
├── storage/
│   ├── __init__.py
│   ├── database.py            # SQLite persistence layer
│   └── api_sender.py          # HTTP POST to remote REST API
├── tests/
│   ├── __init__.py
│   └── test_sensors.py        # 17 unit tests (no hardware needed)
├── data/                      # Auto-created; holds plant_monitor.db
├── example_output.json        # Sample JSON payload
├── wiring_guide.md            # Full GPIO wiring diagrams
├── requirements.txt           # Python dependencies
├── config.env.example         # Configuration template
└── plant_monitor.service      # systemd service unit
```

---

## 4. Installation

```bash
# 1. Clone / copy the project to your Raspberry Pi
git clone <repo-url> ~/plant_monitor
cd ~/plant_monitor

# 2. Install system packages
sudo apt-get update
sudo apt-get install -y python3-pip python3-dev

# 3. Install Python dependencies
pip3 install -r requirements.txt

# 4. Copy and edit configuration
cp config.env.example .env
nano .env   # fill in your settings
```

---

## 5. Configuration

All settings can be supplied as command-line arguments **or** via `.env` variables
(when running as a systemd service).

| CLI flag               | Env var                  | Default              | Description                         |
|------------------------|--------------------------|----------------------|-------------------------------------|
| `--interval`           | `PLANT_INTERVAL`         | `300`                | Seconds between readings            |
| `--dht22-pin`          | `PLANT_DHT22_PIN`        | `4`                  | BCM GPIO pin for DHT22              |
| `--i2c-bus`            | `PLANT_I2C_BUS`          | `1`                  | I²C bus number                     |
| `--bh1750-addr-high`   | `PLANT_BH1750_ADDR_HIGH` | `0`                  | Use 0x5C address instead of 0x23   |
| `--soil-channel`       | `PLANT_SOIL_CHANNEL`     | `0`                  | MCP3008 ADC channel                 |
| `--soil-dry`           | `PLANT_SOIL_DRY_VALUE`   | `620`                | ADC value for dry soil              |
| `--soil-wet`           | `PLANT_SOIL_WET_VALUE`   | `280`                | ADC value for wet soil              |
| `--device-id`          | `PLANT_DEVICE_ID`        | hostname             | Station identifier                  |
| `--location`           | `PLANT_LOCATION`         | `indoor-grow-room`   | Location label                      |
| `--db-path`            | `PLANT_DB_PATH`          | `./data/plant_monitor.db` | SQLite file path             |
| `--api-endpoint`       | `PLANT_API_ENDPOINT`     | *(disabled)*         | Remote API URL                      |
| `--api-token`          | `PLANT_API_TOKEN`        | *(none)*             | Bearer token for API auth           |

### Soil Sensor Calibration

Run once to determine your sensor's dry/wet ADC values:

```python
from sensors.soil_moisture_sensor import SoilMoistureSensor
s = SoilMoistureSensor()
s.calibrate()   # interactive guided calibration
```

Update `--soil-dry` and `--soil-wet` (or `.env`) with the measured values.

---

## 6. Running the Monitor

```bash
# Collect once and print JSON (great for testing)
python3 main.py --once

# Continuous loop every 5 minutes (default)
python3 main.py

# Custom interval (60 seconds) with remote API
python3 main.py --interval 60 \
    --api-endpoint https://myserver.com/api/v1/readings \
    --api-token YOUR_TOKEN

# Verbose debug output
python3 main.py --verbose
```

---

## 7. Python Sensor Modules

### DHT22 — `sensors/dht22_sensor.py`

```python
from sensors.dht22_sensor import DHT22Sensor

sensor = DHT22Sensor(gpio_pin=4)
data = sensor.read()
print(data)
# {'temperature_c': 23.4, 'temperature_f': 74.12, 'humidity': 61.2}
sensor.close()
```

### BH1750 — `sensors/bh1750_sensor.py`

```python
from sensors.bh1750_sensor import BH1750Sensor

sensor = BH1750Sensor(i2c_bus=1)
data = sensor.read()
print(data)
# {'light_lux': 4320.5}
sensor.close()
```

### Soil Moisture — `sensors/soil_moisture_sensor.py`

```python
from sensors.soil_moisture_sensor import SoilMoistureSensor

sensor = SoilMoistureSensor(channel=0, dry_value=620, wet_value=280)
data = sensor.read()
print(data)
# {'soil_moisture_raw': 395, 'soil_moisture_percent': 66.5, 'soil_moisture_voltage': 1.274}
sensor.close()
```

---

## 8. JSON Output Format

Every collection cycle produces a single JSON object:

```json
{
  "schema_version": "1.0",
  "timestamp": "2026-04-21T10:15:00+00:00",
  "device_id": "pi-plant-01",
  "location": "indoor-grow-room",
  "sensors": {
    "environment": {
      "temperature_c": 23.4,
      "temperature_f": 74.12,
      "humidity": 61.2,
      "sensor_model": "DHT22"
    },
    "light": {
      "light_lux": 4320.5,
      "sensor_model": "BH1750FVI"
    },
    "soil": {
      "soil_moisture_raw": 395,
      "soil_moisture_percent": 66.5,
      "soil_moisture_voltage": 1.274,
      "sensor_model": "Capacitive v1.2 + MCP3008"
    }
  },
  "status": {
    "temperature": "ok",
    "humidity": "ok",
    "light": "ok",
    "soil": "ok",
    "overall": "ok"
  }
}
```

### Status Flag Thresholds

| Metric      | `low` if below | `ok` range        | `high` if above |
|-------------|----------------|-------------------|-----------------|
| Temperature | < 18°C         | 18°C – 28°C       | > 28°C          |
| Humidity    | < 40% RH       | 40% – 70% RH      | > 70% RH        |
| Light       | < 500 lux      | 500 – 10,000 lux  | > 10,000 lux    |
| Soil        | < 30%          | 30% – 70%         | > 70%           |

Adjust thresholds in `collector.py → DataCollector._derive_status()` for your specific plant species.

---

## 9. Data Storage

### SQLite (local)

Readings are automatically stored in `./data/plant_monitor.db`.

```python
from storage.database import PlantDatabase

db = PlantDatabase()

# Most recent 10 readings
rows = db.get_recent(limit=10)

# Time-range query
rows = db.get_by_timerange(
    "2026-04-21T00:00:00+00:00",
    "2026-04-21T23:59:59+00:00"
)

# Total count
print(db.count())
```

Schema:
```sql
CREATE TABLE sensor_readings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT,       -- ISO-8601 UTC
    device_id     TEXT,
    temperature_c REAL,
    temperature_f REAL,
    humidity      REAL,
    light_lux     REAL,
    soil_raw      INTEGER,
    soil_percent  REAL,
    soil_voltage  REAL,
    raw_json      TEXT        -- full payload for future-proofing
);
```

### REST API (optional)

Set `--api-endpoint` to enable. The system POSTs the full JSON payload
with automatic retry (3 attempts, exponential back-off).

```bash
# Example with a self-hosted API
python3 main.py --api-endpoint https://myserver.com/api/readings \
                --api-token my-secret-token
```

---

## 10. Running as a System Service

```bash
# Install the systemd unit
sudo cp plant_monitor.service /etc/systemd/system/

# Edit the paths/user if needed
sudo nano /etc/systemd/system/plant_monitor.service

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable plant_monitor
sudo systemctl start plant_monitor

# Monitor logs
journalctl -u plant_monitor -f
```

---

## 11. Tests

```bash
# Run all 17 unit tests (no hardware required)
python3 -m pytest tests/ -v

# With coverage report
pip3 install pytest-cov
python3 -m pytest tests/ -v --cov=. --cov-report=term-missing
```

Test coverage includes:
- DHT22: stub mode, retry logic, °F conversion
- BH1750: lux calculation from raw I²C bytes
- Soil sensor: dry/wet/midpoint percentage calculations
- Database: insert, retrieve, count, time-range query, JSON round-trip
- Collector: full pipeline with mocked sensors, status flag logic
