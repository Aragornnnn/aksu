"""
DHT22 Sensor Module — Temperature & Humidity
=============================================
Sensor  : DHT22 (AM2302)
Measures: Temperature (-40°C to +80°C, ±0.5°C) and Humidity (0–100% RH, ±2–5%)
Protocol: Single-wire digital
Library : Adafruit_DHT  (pip install Adafruit_DHT)
          OR adafruit-circuitpython-dht (newer boards)
"""

import time
import logging
from typing import Any, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Try to import the real Adafruit DHT library; fall back to a software stub
# so the module can be imported / unit-tested on non-Pi hardware.
# ---------------------------------------------------------------------------
_adafruit_dht_legacy: Any = None
_adafruit_dht_cp: Any = None
_board: Any = None
_LIBRARY = "stub"

try:
    import Adafruit_DHT as _adafruit_dht_legacy  # type: ignore  # noqa: N811

    _LIBRARY = "adafruit_legacy"
except ImportError:
    try:
        import adafruit_dht as _adafruit_dht_cp  # type: ignore  # noqa: N811
        import board as _board  # type: ignore  # noqa: N811

        _LIBRARY = "circuitpython"
    except ImportError:
        logger.warning(
            "No DHT library found — using stub (returns None). "
            "Install 'Adafruit_DHT' or 'adafruit-circuitpython-dht'."
        )


class DHT22Sensor:
    """
    Read temperature and humidity from a DHT22 sensor.

    Parameters
    ----------
    gpio_pin : int
        BCM-numbered GPIO pin connected to the DATA line of the DHT22.
        Default: 4  (physical pin 7).
    max_retries : int
        Number of read attempts before giving up (the DHT22 occasionally
        returns None due to timing sensitivity).
    retry_delay : float
        Seconds to wait between retries.
    """

    def __init__(
        self, gpio_pin: int = 4, max_retries: int = 5, retry_delay: float = 2.0
    ) -> None:
        self.gpio_pin = gpio_pin
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._device: Any = None

        if _LIBRARY == "adafruit_legacy":
            self._sensor_type = _adafruit_dht_legacy.DHT22
        elif _LIBRARY == "circuitpython" and _adafruit_dht_cp and _board:
            pin = getattr(_board, f"D{gpio_pin}")
            self._device = _adafruit_dht_cp.DHT22(pin)

    # ------------------------------------------------------------------
    def read(self) -> dict:
        """
        Return a dict with 'temperature_c', 'temperature_f', 'humidity'.
        Values are None when the read fails after all retries.
        """
        temperature_c, humidity = self._read_with_retry()

        temperature_f: Optional[float] = None
        if temperature_c is not None:
            temperature_f = round(temperature_c * 9 / 5 + 32, 2)

        return {
            "temperature_c": temperature_c,
            "temperature_f": temperature_f,
            "humidity": humidity,
        }

    # ------------------------------------------------------------------
    def _read_with_retry(self) -> Tuple[Optional[float], Optional[float]]:
        for attempt in range(1, self.max_retries + 1):
            try:
                temp, hum = self._single_read()
                if temp is not None and hum is not None:
                    logger.debug(
                        "DHT22 read OK (attempt %d): %.1f°C, %.1f%%", attempt, temp, hum
                    )
                    return round(float(temp), 2), round(float(hum), 2)
            except Exception as exc:
                logger.warning("DHT22 read error (attempt %d): %s", attempt, exc)

            if attempt < self.max_retries:
                time.sleep(self.retry_delay)

        logger.error("DHT22 failed after %d attempts.", self.max_retries)
        return None, None

    # ------------------------------------------------------------------
    def _single_read(self) -> Tuple[Optional[float], Optional[float]]:
        if _LIBRARY == "adafruit_legacy" and _adafruit_dht_legacy is not None:
            humidity, temperature = _adafruit_dht_legacy.read_retry(
                self._sensor_type, self.gpio_pin, retries=1
            )
            return temperature, humidity

        if _LIBRARY == "circuitpython" and self._device is not None:
            temp = self._device.temperature
            hum = self._device.humidity
            return temp, hum

        # Stub — always returns None
        return None, None

    # ------------------------------------------------------------------
    def close(self) -> None:
        """Release resources (circuitpython device only)."""
        if _LIBRARY == "circuitpython" and self._device:
            self._device.exit()
