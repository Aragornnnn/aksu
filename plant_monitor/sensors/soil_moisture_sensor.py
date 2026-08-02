"""
Soil Moisture Sensor Module — Capacitive Sensor via MCP3008 ADC
===============================================================
Sensor  : Capacitive Soil Moisture Sensor v1.2 (analog output)
ADC     : MCP3008 — 10-bit SPI analog-to-digital converter
Measures: Volumetric soil moisture (0–100% calibrated scale)
Protocol: SPI (via MCP3008)
Library : spidev  (pip install spidev)

Why capacitive instead of resistive?
  ✓ No metal electrodes in soil → no corrosion, longer lifespan
  ✓ More accurate readings (does not depend on ion conductivity)

SPI Pins on Raspberry Pi 4:
  MOSI → GPIO 10 (physical pin 19)
  MISO → GPIO  9 (physical pin 21)
  SCLK → GPIO 11 (physical pin 23)
  CE0  → GPIO  8 (physical pin 24)   ← chip select used here

MCP3008 Channel Assignment:
  CH0 → Soil moisture sensor analog output
  (CH1–CH7 available for additional sensors)
"""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# MCP3008 SPI settings
_SPI_BUS = 0
_SPI_DEVICE = 0  # CE0
_SPI_SPEED = 1_350_000  # 1.35 MHz (max for MCP3008)
_MCP3008_VREF = 3.3  # Reference voltage (Pi GPIO is 3.3 V)

# ---------------------------------------------------------------------------
_spidev: Any = None
try:
    import spidev as _spidev  # type: ignore  # noqa: N811
except ImportError:
    logger.warning(
        "spidev not found — soil moisture sensor will return stub data. "
        "Install with: pip install spidev"
    )


class SoilMoistureSensor:
    """
    Read soil moisture via a capacitive sensor connected to an MCP3008 ADC.

    Calibration
    -----------
    The raw ADC value ranges from 0 (10-bit: 0) to 1023.
    Typical calibration values (measure these for YOUR sensor):
      DRY_VALUE  ≈ 620  (sensor in air / dry soil)
      WET_VALUE  ≈ 280  (sensor fully submerged in water)

    Parameters
    ----------
    channel : int
        MCP3008 ADC channel (0–7) the sensor is wired to.
    dry_value : int
        ADC reading for completely dry soil / air.
    wet_value : int
        ADC reading for fully saturated / in-water reading.
    spi_bus : int
        SPI bus number (usually 0 on Raspberry Pi).
    spi_device : int
        SPI device / chip-enable (0 = CE0, 1 = CE1).
    """

    def __init__(
        self,
        channel: int = 0,
        dry_value: int = 620,
        wet_value: int = 280,
        spi_bus: int = _SPI_BUS,
        spi_device: int = _SPI_DEVICE,
    ) -> None:
        self.channel = channel
        self.dry_value = dry_value
        self.wet_value = wet_value
        self._spi: Any = None

        if _spidev is not None:
            try:
                self._spi = _spidev.SpiDev()
                self._spi.open(spi_bus, spi_device)
                self._spi.max_speed_hz = _SPI_SPEED
                self._spi.mode = 0b00
            except Exception as exc:
                logger.error("SoilMoistureSensor SPI init failed: %s", exc)
                self._spi = None

    # ------------------------------------------------------------------
    def read(self) -> dict:
        """
        Return a dict with:
          'soil_moisture_raw'     : raw 10-bit ADC value (0–1023)
          'soil_moisture_percent' : calibrated moisture percentage (0–100)
          'soil_moisture_voltage' : sensor output voltage (V)
        """
        raw = self._read_adc()
        percent: Optional[float] = None
        voltage: Optional[float] = None

        if raw is not None:
            voltage = round(raw * _MCP3008_VREF / 1023.0, 3)
            # Clamp and invert: higher ADC → drier soil
            clamped = max(self.wet_value, min(self.dry_value, raw))
            percent = round(
                (self.dry_value - clamped) / (self.dry_value - self.wet_value) * 100,
                1,
            )

        return {
            "soil_moisture_raw": raw,
            "soil_moisture_percent": percent,
            "soil_moisture_voltage": voltage,
        }

    # ------------------------------------------------------------------
    def _read_adc(self) -> Optional[int]:
        """Read a single 10-bit value from MCP3008 via SPI."""
        if self._spi is None:
            return None

        try:
            # MCP3008 SPI protocol:
            #   Byte 0: start bit  = 0x01
            #   Byte 1: single-ended channel select (bits 7-4)
            #   Byte 2: don't care
            cmd = [0x01, (0x08 | self.channel) << 4, 0x00]
            reply = self._spi.xfer2(cmd)
            # 10-bit result packed into last two bytes
            raw = ((reply[1] & 0x03) << 8) | reply[2]
            logger.debug("MCP3008 CH%d raw ADC: %d", self.channel, raw)
            return raw
        except Exception as exc:
            logger.error("SoilMoistureSensor read error: %s", exc)
            return None

    # ------------------------------------------------------------------
    def calibrate(self) -> None:
        """
        Interactive calibration helper.
        Run this once with sensor in dry soil, then in water.
        """
        print("\n=== Soil Moisture Sensor Calibration ===")
        input("Place sensor in DRY soil / air, then press ENTER...")
        dry = self._read_adc()
        print(f"  Dry ADC value: {dry}")

        input("Now submerge sensor in water, then press ENTER...")
        wet = self._read_adc()
        print(f"  Wet ADC value: {wet}")

        if dry is not None and wet is not None:
            self.dry_value = dry
            self.wet_value = wet
            print(f"\nCalibration complete. Set dry_value={dry}, wet_value={wet}")
        else:
            print("Calibration failed — ADC returned None.")

    # ------------------------------------------------------------------
    def close(self) -> None:
        """Release the SPI bus."""
        if self._spi is not None:
            self._spi.close()
            self._spi = None
