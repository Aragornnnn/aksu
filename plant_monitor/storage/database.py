"""
SQLite Storage Module
=====================
Persists plant sensor readings to a local SQLite database.

Schema
------
Table: sensor_readings
  id               INTEGER  PRIMARY KEY AUTOINCREMENT
  timestamp        TEXT     ISO-8601 UTC timestamp
  device_id        TEXT     Identifier for this Raspberry Pi / plant station
  temperature_c    REAL     Celsius
  temperature_f    REAL     Fahrenheit
  humidity         REAL     Relative humidity %
  light_lux        REAL     Ambient light in lux
  soil_raw         INTEGER  Raw 10-bit ADC value
  soil_percent     REAL     Calibrated moisture %
  soil_voltage     REAL     Sensor output voltage (V)
  raw_json         TEXT     Full JSON payload (for future extensibility)
"""

import json
import logging
import sqlite3
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(__file__).parent.parent / "data" / "plant_monitor.db"


class PlantDatabase:
    """
    Thin wrapper around a SQLite database for plant sensor readings.

    Parameters
    ----------
    db_path : Path or str
        Path to the SQLite file.  Parent directories are created automatically.
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._connect()
        self._create_tables()

    # ------------------------------------------------------------------
    def _connect(self) -> None:
        self._conn = sqlite3.connect(
            str(self.db_path),
            detect_types=sqlite3.PARSE_DECLTYPES,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        # WAL mode for better concurrent-read performance
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        logger.info("Connected to SQLite database: %s", self.db_path)

    # ------------------------------------------------------------------
    def _create_tables(self) -> None:
        assert self._conn is not None
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp     TEXT    NOT NULL,
                device_id     TEXT    NOT NULL DEFAULT 'pi-plant-01',
                temperature_c REAL,
                temperature_f REAL,
                humidity      REAL,
                light_lux     REAL,
                soil_raw      INTEGER,
                soil_percent  REAL,
                soil_voltage  REAL,
                raw_json      TEXT
            );
            """
        )
        # Index for time-range queries
        self._conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_readings_timestamp
            ON sensor_readings (timestamp);
            """
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    def insert_reading(self, payload: dict) -> int:
        """
        Insert one sensor reading.

        Parameters
        ----------
        payload : dict
            The full JSON payload produced by the collector.

        Returns
        -------
        int
            The rowid of the newly inserted row.
        """
        assert self._conn is not None
        sensors = payload.get("sensors", {})
        env = sensors.get("environment", {})
        light = sensors.get("light", {})
        soil = sensors.get("soil", {})

        cursor = self._conn.execute(
            """
            INSERT INTO sensor_readings
                (timestamp, device_id,
                 temperature_c, temperature_f, humidity,
                 light_lux,
                 soil_raw, soil_percent, soil_voltage,
                 raw_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.get("timestamp"),
                payload.get("device_id", "pi-plant-01"),
                env.get("temperature_c"),
                env.get("temperature_f"),
                env.get("humidity"),
                light.get("light_lux"),
                soil.get("soil_moisture_raw"),
                soil.get("soil_moisture_percent"),
                soil.get("soil_moisture_voltage"),
                json.dumps(payload),
            ),
        )
        self._conn.commit()
        row_id: int = cursor.lastrowid or 0
        logger.debug("Inserted reading id=%d at %s", row_id, payload.get("timestamp"))
        return row_id

    # ------------------------------------------------------------------
    def get_recent(self, limit: int = 10) -> list:
        """Return the *limit* most-recent readings as a list of dicts."""
        assert self._conn is not None
        cursor = self._conn.execute(
            "SELECT * FROM sensor_readings ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(row) for row in cursor.fetchall()]

    # ------------------------------------------------------------------
    def get_by_timerange(self, start_iso: str, end_iso: str) -> list:
        """Return readings between two ISO-8601 UTC timestamps."""
        assert self._conn is not None
        cursor = self._conn.execute(
            """
            SELECT * FROM sensor_readings
            WHERE timestamp BETWEEN ? AND ?
            ORDER BY timestamp ASC
            """,
            (start_iso, end_iso),
        )
        return [dict(row) for row in cursor.fetchall()]

    # ------------------------------------------------------------------
    def count(self) -> int:
        """Return total number of stored readings."""
        assert self._conn is not None
        row = self._conn.execute(
            "SELECT COUNT(*) as cnt FROM sensor_readings"
        ).fetchone()
        return int(row["cnt"])

    # ------------------------------------------------------------------
    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    def __enter__(self) -> "PlantDatabase":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
