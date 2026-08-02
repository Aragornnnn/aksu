"""
Data Collector — Aggregates all sensor readings into a single JSON payload
==========================================================================
Reads from:
  • DHT22   → temperature (°C / °F) + relative humidity
  • BH1750  → light intensity (lux)
  • Capacitive soil moisture sensor (via MCP3008 ADC) → moisture %

Produces a timestamped JSON payload, saves it to SQLite, and optionally
forwards it to a remote REST API.
"""

import json
import logging
import socket
import uuid
from datetime import datetime, timezone
from typing import Optional

from sensors.dht22_sensor import DHT22Sensor
from sensors.bh1750_sensor import BH1750Sensor
from sensors.soil_moisture_sensor import SoilMoistureSensor
from storage.database import PlantDatabase
from storage.api_sender import APISender

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration dataclass (plain dict alternative — no extra deps)
# ---------------------------------------------------------------------------
class CollectorConfig:
    """Runtime configuration for the DataCollector."""

    def __init__(
        self,
        # Sensor GPIO / bus settings
        dht22_gpio_pin: int = 4,
        bh1750_i2c_bus: int = 1,
        bh1750_addr_high: bool = False,
        soil_adc_channel: int = 0,
        soil_dry_value: int = 620,
        soil_wet_value: int = 280,
        # Station identification
        device_id: Optional[str] = None,
        location: str = "indoor-grow-room",
        # Storage
        db_path: Optional[str] = None,
        # Remote API (optional)
        api_endpoint: Optional[str] = None,
        api_token: Optional[str] = None,
    ) -> None:
        self.dht22_gpio_pin = dht22_gpio_pin
        self.bh1750_i2c_bus = bh1750_i2c_bus
        self.bh1750_addr_high = bh1750_addr_high
        self.soil_adc_channel = soil_adc_channel
        self.soil_dry_value = soil_dry_value
        self.soil_wet_value = soil_wet_value
        self.device_id = device_id or self._default_device_id()
        self.location = location
        self.db_path = db_path
        self.api_endpoint = api_endpoint
        self.api_token = api_token

    @staticmethod
    def _default_device_id() -> str:
        try:
            return socket.gethostname()
        except Exception:
            return f"pi-{uuid.uuid4().hex[:8]}"


# ---------------------------------------------------------------------------
class DataCollector:
    """
    Orchestrates sensor reads, JSON packaging, local storage, and API upload.

    Usage
    -----
    >>> cfg = CollectorConfig(api_endpoint="https://myserver.com/api/readings")
    >>> with DataCollector(cfg) as dc:
    ...     payload = dc.collect()
    ...     print(json.dumps(payload, indent=2))
    """

    def __init__(self, config: Optional[CollectorConfig] = None) -> None:
        self.cfg = config or CollectorConfig()

        # Initialise sensors
        self._dht22 = DHT22Sensor(gpio_pin=self.cfg.dht22_gpio_pin)
        self._bh1750 = BH1750Sensor(
            i2c_bus=self.cfg.bh1750_i2c_bus,
            addr_high=self.cfg.bh1750_addr_high,
        )
        self._soil = SoilMoistureSensor(
            channel=self.cfg.soil_adc_channel,
            dry_value=self.cfg.soil_dry_value,
            wet_value=self.cfg.soil_wet_value,
        )

        # Initialise storage
        from pathlib import Path as _Path

        self._db = PlantDatabase(
            db_path=_Path(self.cfg.db_path) if self.cfg.db_path else None
        )

        # Initialise API sender (optional)
        self._api: Optional[APISender] = None
        if self.cfg.api_endpoint:
            self._api = APISender(
                endpoint_url=self.cfg.api_endpoint,
                auth_token=self.cfg.api_token,
            )

    # ------------------------------------------------------------------
    def collect(self) -> dict:
        """
        Read all sensors, build the JSON payload, persist it, and return it.

        Returns
        -------
        dict
            The full sensor payload (also serialisable to JSON).
        """
        timestamp = datetime.now(timezone.utc).isoformat()

        # --- Read sensors ---
        env_data = self._dht22.read()
        light_data = self._bh1750.read()
        soil_data = self._soil.read()

        # --- Build payload ---
        payload = self._build_payload(timestamp, env_data, light_data, soil_data)

        # --- Persist locally ---
        try:
            row_id = self._db.insert_reading(payload)
            payload["_db_row_id"] = row_id
        except Exception as exc:
            logger.error("DB insert failed: %s", exc)

        # --- Send to API (best-effort) ---
        if self._api:
            clean_payload = {k: v for k, v in payload.items() if not k.startswith("_")}
            sent = self._api.send(clean_payload)
            payload["_api_sent"] = sent

        logger.info(
            "Collected at %s | T=%.1f°C H=%.1f%% L=%.1f lux Soil=%.1f%%",
            timestamp,
            env_data.get("temperature_c") or 0,
            env_data.get("humidity") or 0,
            light_data.get("light_lux") or 0,
            soil_data.get("soil_moisture_percent") or 0,
        )
        return payload

    # ------------------------------------------------------------------
    def _build_payload(
        self,
        timestamp: str,
        env: dict,
        light: dict,
        soil: dict,
    ) -> dict:
        """Construct the canonical JSON payload."""
        return {
            "schema_version": "1.0",
            "timestamp": timestamp,
            "device_id": self.cfg.device_id,
            "location": self.cfg.location,
            "sensors": {
                "environment": {
                    "temperature_c": env.get("temperature_c"),
                    "temperature_f": env.get("temperature_f"),
                    "humidity": env.get("humidity"),
                    "sensor_model": "DHT22",
                },
                "light": {
                    "light_lux": light.get("light_lux"),
                    "sensor_model": "BH1750FVI",
                },
                "soil": {
                    "soil_moisture_raw": soil.get("soil_moisture_raw"),
                    "soil_moisture_percent": soil.get("soil_moisture_percent"),
                    "soil_moisture_voltage": soil.get("soil_moisture_voltage"),
                    "sensor_model": "Capacitive v1.2 + MCP3008",
                },
            },
            "status": self._derive_status(env, light, soil),
        }

    # ------------------------------------------------------------------
    @staticmethod
    def _derive_status(env: dict, light: dict, soil: dict) -> dict:
        """
        Produce simple health flags so consumers can quickly act on alerts.
        Thresholds are typical for most common houseplants — tune as needed.
        """
        temp = env.get("temperature_c")
        hum = env.get("humidity")
        lux = light.get("light_lux")
        moist = soil.get("soil_moisture_percent")

        def flag(value: Optional[float], low: float, high: float) -> str:
            if value is None:
                return "unknown"
            if value < low:
                return "low"
            if value > high:
                return "high"
            return "ok"

        return {
            "temperature": flag(temp, 18.0, 28.0),  # °C comfort range
            "humidity": flag(hum, 40.0, 70.0),  # % RH comfort range
            "light": flag(lux, 500.0, 10000.0),  # lux range for growth
            "soil": flag(moist, 30.0, 70.0),  # % moisture range
            "overall": "ok",  # can be upgraded to "alert" by downstream logic
        }

    # ------------------------------------------------------------------
    def close(self) -> None:
        """Release all hardware and database resources."""
        self._dht22.close()
        self._bh1750.close()
        self._soil.close()
        self._db.close()

    def __enter__(self) -> "DataCollector":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
