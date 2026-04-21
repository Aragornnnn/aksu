"""
BH1750 Sensor Module — Light Intensity
=======================================
Sensor  : BH1750FVI
Measures: Ambient light intensity (1–65535 lux, ±20%)
Protocol: I²C  (address 0x23 with ADDR pin LOW, 0x5C with ADDR pin HIGH)
Library : smbus2  (pip install smbus2)

I²C Pins on Raspberry Pi 4:
  SDA → GPIO 2 (physical pin 3)
  SCL → GPIO 3 (physical pin 5)
"""

import time
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# BH1750 I²C register / command constants
_BH1750_ADDR_LOW = 0x23  # ADDR pin tied to GND
_BH1750_ADDR_HIGH = 0x5C  # ADDR pin tied to VCC

# Measurement mode opcodes
_POWER_ON = 0x01
_RESET = 0x07
_CONT_H_RES_MODE = 0x10  # Continuous high-resolution mode (1 lux)
_CONT_H_RES_MODE2 = 0x11  # Continuous high-resolution mode 2 (0.5 lux)
_CONT_L_RES_MODE = 0x13  # Continuous low-resolution mode  (4 lux)
_ONE_H_RES_MODE = 0x20  # One-time high-resolution mode
_ONE_H_RES_MODE2 = 0x21
_ONE_L_RES_MODE = 0x23

# Measurement time constants (seconds)
_H_RES_WAIT = 0.18  # datasheet: 120 ms typical, 180 ms max
_L_RES_WAIT = 0.024  # datasheet: 16 ms typical,  24 ms max

# ---------------------------------------------------------------------------
_smbus2: Any = None
try:
    import smbus2 as _smbus2  # type: ignore  # noqa: N811
except ImportError:
    logger.warning(
        "smbus2 not found — BH1750 will return stub data. "
        "Install with: pip install smbus2"
    )


class BH1750Sensor:
    """
    Read ambient light from a BH1750FVI sensor over I²C.

    Parameters
    ----------
    i2c_bus : int
        I²C bus number.  On Raspberry Pi 4 this is always **1**.
    addr_high : bool
        False → use 0x23 (ADDR pin = GND).
        True  → use 0x5C (ADDR pin = VCC).
    mode : int
        Measurement mode opcode.  Defaults to CONT_H_RES_MODE (0x10).
    """

    def __init__(
        self, i2c_bus: int = 1, addr_high: bool = False, mode: int = _CONT_H_RES_MODE
    ) -> None:
        self.address = _BH1750_ADDR_HIGH if addr_high else _BH1750_ADDR_LOW
        self.mode = mode
        self._bus_number = i2c_bus
        self._bus: Any = None

        if _smbus2 is not None:
            try:
                self._bus = _smbus2.SMBus(i2c_bus)
                self._init_sensor()
            except Exception as exc:
                logger.error("BH1750 init failed: %s", exc)
                self._bus = None

    # ------------------------------------------------------------------
    def _init_sensor(self) -> None:
        self._bus.write_byte(self.address, _POWER_ON)
        time.sleep(0.01)
        self._bus.write_byte(self.address, _RESET)
        time.sleep(0.01)
        self._bus.write_byte(self.address, self.mode)
        time.sleep(_H_RES_WAIT)

    # ------------------------------------------------------------------
    def read(self) -> dict:
        """
        Return a dict with 'light_lux'.
        Value is None when the read fails or hardware is unavailable.
        """
        lux = self._read_lux()
        return {"light_lux": lux}

    # ------------------------------------------------------------------
    def _read_lux(self) -> Optional[float]:
        if self._bus is None:
            return None

        try:
            # Request a fresh one-time measurement if needed, or re-use
            # the continuous mode that was set during __init__.
            data = self._bus.read_i2c_block_data(self.address, self.mode, 2)
            raw = (data[0] << 8) | data[1]
            # Convert raw value to lux: divide by 1.2 (measurement accuracy ratio)
            lux = round(raw / 1.2, 2)
            logger.debug("BH1750 read OK: %.2f lux", lux)
            return lux
        except Exception as exc:
            logger.error("BH1750 read error: %s", exc)
            return None

    # ------------------------------------------------------------------
    def close(self) -> None:
        """Release the I²C bus."""
        if self._bus is not None:
            self._bus.close()
            self._bus = None
