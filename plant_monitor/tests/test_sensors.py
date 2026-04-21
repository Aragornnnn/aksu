"""
Unit tests for the plant monitor sensor modules.
Runs entirely in software — no hardware required.
"""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# DHT22 tests
# ---------------------------------------------------------------------------
class TestDHT22Sensor:
    def test_read_returns_expected_keys(self):
        from sensors.dht22_sensor import DHT22Sensor

        s = DHT22Sensor(gpio_pin=4)
        result = s.read()
        assert "temperature_c" in result
        assert "temperature_f" in result
        assert "humidity" in result

    def test_stub_returns_none_values(self):
        """In stub mode (no hardware library) values should be None."""
        from sensors.dht22_sensor import DHT22Sensor, _LIBRARY

        if _LIBRARY != "stub":
            pytest.skip("Hardware library is installed; skip stub test.")
        s = DHT22Sensor()
        result = s.read()
        assert result["temperature_c"] is None
        assert result["humidity"] is None

    def test_fahrenheit_conversion(self):
        """temperature_f = temperature_c * 9/5 + 32"""
        from sensors.dht22_sensor import DHT22Sensor

        s = DHT22Sensor()
        # Inject a fake successful read
        s._single_read = lambda: (25.0, 60.0)  # type: ignore[method-assign]
        result = s.read()
        assert result["temperature_c"] == 25.0
        assert result["temperature_f"] == pytest.approx(77.0, abs=0.01)
        assert result["humidity"] == 60.0


# ---------------------------------------------------------------------------
# BH1750 tests
# ---------------------------------------------------------------------------
class TestBH1750Sensor:
    def test_read_returns_expected_keys(self):
        from sensors.bh1750_sensor import BH1750Sensor

        s = BH1750Sensor()
        result = s.read()
        assert "light_lux" in result

    def test_stub_returns_none_when_no_bus(self):
        from sensors.bh1750_sensor import BH1750Sensor

        s = BH1750Sensor()
        # Force no bus
        s._bus = None
        result = s.read()
        assert result["light_lux"] is None

    def test_lux_calculation(self):
        """Raw value 1200 → 1200 / 1.2 = 1000 lux"""
        from sensors.bh1750_sensor import BH1750Sensor

        s = BH1750Sensor()
        mock_bus = MagicMock()
        mock_bus.read_i2c_block_data.return_value = [0x04, 0xB0]  # 0x04B0 = 1200
        s._bus = mock_bus
        result = s.read()
        assert result["light_lux"] == pytest.approx(1000.0, abs=0.1)


# ---------------------------------------------------------------------------
# Soil Moisture tests
# ---------------------------------------------------------------------------
class TestSoilMoistureSensor:
    def test_read_returns_expected_keys(self):
        from sensors.soil_moisture_sensor import SoilMoistureSensor

        s = SoilMoistureSensor()
        result = s.read()
        assert "soil_moisture_raw" in result
        assert "soil_moisture_percent" in result
        assert "soil_moisture_voltage" in result

    def test_stub_returns_none_when_no_spi(self):
        from sensors.soil_moisture_sensor import SoilMoistureSensor

        s = SoilMoistureSensor()
        s._spi = None
        result = s.read()
        assert result["soil_moisture_raw"] is None
        assert result["soil_moisture_percent"] is None

    def test_percentage_fully_wet(self):
        """ADC == wet_value → 100% moisture"""
        from sensors.soil_moisture_sensor import SoilMoistureSensor

        s = SoilMoistureSensor(dry_value=620, wet_value=280)
        s._read_adc = lambda: 280  # type: ignore[method-assign]
        result = s.read()
        assert result["soil_moisture_percent"] == pytest.approx(100.0)

    def test_percentage_fully_dry(self):
        """ADC == dry_value → 0% moisture"""
        from sensors.soil_moisture_sensor import SoilMoistureSensor

        s = SoilMoistureSensor(dry_value=620, wet_value=280)
        s._read_adc = lambda: 620  # type: ignore[method-assign]
        result = s.read()
        assert result["soil_moisture_percent"] == pytest.approx(0.0)

    def test_percentage_midpoint(self):
        """ADC halfway between dry and wet → ~50%"""
        from sensors.soil_moisture_sensor import SoilMoistureSensor

        s = SoilMoistureSensor(dry_value=620, wet_value=280)
        mid = (620 + 280) // 2  # 450
        s._read_adc = lambda: mid  # type: ignore[method-assign]
        result = s.read()
        assert 45 <= result["soil_moisture_percent"] <= 55


# ---------------------------------------------------------------------------
# Database tests
# ---------------------------------------------------------------------------
class TestPlantDatabase:
    def _sample_payload(self, ts: str = "2026-04-21T10:00:00+00:00") -> dict:
        return {
            "schema_version": "1.0",
            "timestamp": ts,
            "device_id": "pi-test-01",
            "location": "test-lab",
            "sensors": {
                "environment": {
                    "temperature_c": 22.5,
                    "temperature_f": 72.5,
                    "humidity": 55.0,
                },
                "light": {"light_lux": 3000.0},
                "soil": {
                    "soil_moisture_raw": 450,
                    "soil_moisture_percent": 50.0,
                    "soil_moisture_voltage": 1.45,
                },
            },
            "status": {"temperature": "ok", "humidity": "ok"},
        }

    def test_insert_and_retrieve(self):
        from storage.database import PlantDatabase

        with tempfile.TemporaryDirectory() as tmpdir:
            db = PlantDatabase(db_path=Path(tmpdir) / "test.db")
            payload = self._sample_payload()
            row_id = db.insert_reading(payload)
            assert row_id >= 1

            recent = db.get_recent(limit=5)
            assert len(recent) == 1
            assert recent[0]["temperature_c"] == 22.5
            assert recent[0]["device_id"] == "pi-test-01"
            db.close()

    def test_count(self):
        from storage.database import PlantDatabase

        with tempfile.TemporaryDirectory() as tmpdir:
            db = PlantDatabase(db_path=Path(tmpdir) / "test.db")
            db.insert_reading(self._sample_payload("2026-04-21T10:00:00+00:00"))
            db.insert_reading(self._sample_payload("2026-04-21T10:05:00+00:00"))
            assert db.count() == 2
            db.close()

    def test_raw_json_round_trip(self):
        from storage.database import PlantDatabase

        with tempfile.TemporaryDirectory() as tmpdir:
            db = PlantDatabase(db_path=Path(tmpdir) / "test.db")
            payload = self._sample_payload()
            db.insert_reading(payload)
            row = db.get_recent(1)[0]
            stored = json.loads(row["raw_json"])
            assert stored["sensors"]["light"]["light_lux"] == 3000.0
            db.close()

    def test_timerange_query(self):
        from storage.database import PlantDatabase

        with tempfile.TemporaryDirectory() as tmpdir:
            db = PlantDatabase(db_path=Path(tmpdir) / "test.db")
            db.insert_reading(self._sample_payload("2026-04-21T08:00:00+00:00"))
            db.insert_reading(self._sample_payload("2026-04-21T10:00:00+00:00"))
            db.insert_reading(self._sample_payload("2026-04-21T12:00:00+00:00"))
            rows = db.get_by_timerange(
                "2026-04-21T09:00:00+00:00",
                "2026-04-21T11:00:00+00:00",
            )
            assert len(rows) == 1
            db.close()


# ---------------------------------------------------------------------------
# Collector integration test (fully mocked)
# ---------------------------------------------------------------------------
class TestDataCollector:
    def test_collect_returns_required_keys(self):
        from collector import DataCollector, CollectorConfig

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = CollectorConfig(db_path=str(Path(tmpdir) / "test.db"))
            with DataCollector(cfg) as dc:
                # Stub sensor reads
                dc._dht22.read = lambda: {  # type: ignore[method-assign]
                    "temperature_c": 23.0,
                    "temperature_f": 73.4,
                    "humidity": 58.0,
                }
                dc._bh1750.read = lambda: {"light_lux": 2500.0}  # type: ignore[method-assign]
                dc._soil.read = lambda: {  # type: ignore[method-assign]
                    "soil_moisture_raw": 400,
                    "soil_moisture_percent": 65.0,
                    "soil_moisture_voltage": 1.28,
                }
                payload = dc.collect()

            assert "timestamp" in payload
            assert "device_id" in payload
            assert "sensors" in payload
            assert "status" in payload
            assert payload["sensors"]["environment"]["temperature_c"] == 23.0
            assert payload["sensors"]["light"]["light_lux"] == 2500.0
            assert payload["sensors"]["soil"]["soil_moisture_percent"] == 65.0

    def test_status_flags(self):
        from collector import DataCollector

        env = {"temperature_c": 15.0, "humidity": 55.0}  # temp LOW
        light = {"light_lux": 6000.0}  # ok
        soil = {"soil_moisture_percent": 20.0}  # soil LOW
        status = DataCollector._derive_status(env, light, soil)
        assert status["temperature"] == "low"
        assert status["light"] == "ok"
        assert status["soil"] == "low"
