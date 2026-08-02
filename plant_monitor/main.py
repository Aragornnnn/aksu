"""
Plant Monitor — Main Entry Point
=================================
Runs the data collection loop on a configurable interval (default: every
5 minutes) and handles graceful shutdown on SIGINT / SIGTERM.

Quick start
-----------
    # Default: collect every 5 minutes, store in ./data/plant_monitor.db
    python main.py

    # Custom interval (seconds) and remote API
    python main.py --interval 300 --api-endpoint https://myserver.com/api/readings

    # One-shot (useful for cron jobs)
    python main.py --once

    # Enable verbose logging
    python main.py --verbose
"""

import argparse
import json
import logging
import os
import signal
import sys
import time

# ---------------------------------------------------------------------------
# Allow running from the project root without installing as a package
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(__file__))

from collector import DataCollector, CollectorConfig  # noqa: E402

# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("plant_monitor")

# ---------------------------------------------------------------------------
_SHUTDOWN = False


def _handle_signal(sig: int, _frame: object) -> None:
    global _SHUTDOWN
    logger.info("Signal %d received — shutting down gracefully …", sig)
    _SHUTDOWN = True


signal.signal(signal.SIGINT, _handle_signal)
signal.signal(signal.SIGTERM, _handle_signal)


# ---------------------------------------------------------------------------
def build_config(args: argparse.Namespace) -> CollectorConfig:
    return CollectorConfig(
        dht22_gpio_pin=args.dht22_pin,
        bh1750_i2c_bus=args.i2c_bus,
        bh1750_addr_high=args.bh1750_addr_high,
        soil_adc_channel=args.soil_channel,
        soil_dry_value=args.soil_dry,
        soil_wet_value=args.soil_wet,
        device_id=args.device_id or None,
        location=args.location,
        db_path=args.db_path or None,
        api_endpoint=args.api_endpoint or None,
        api_token=args.api_token or None,
    )


# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Indoor Plant Growth Monitor — Sensor Data Collector"
    )

    # Scheduling
    parser.add_argument(
        "--interval",
        type=int,
        default=300,
        metavar="SECONDS",
        help="Seconds between readings (default: 300 = 5 min)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Collect a single reading, print JSON, then exit",
    )

    # Sensor hardware
    parser.add_argument(
        "--dht22-pin",
        type=int,
        default=4,
        help="BCM GPIO pin for DHT22 DATA (default: 4)",
    )
    parser.add_argument(
        "--i2c-bus", type=int, default=1, help="I²C bus for BH1750 (default: 1)"
    )
    parser.add_argument(
        "--bh1750-addr-high",
        action="store_true",
        help="Use I²C address 0x5C instead of 0x23",
    )
    parser.add_argument(
        "--soil-channel",
        type=int,
        default=0,
        help="MCP3008 ADC channel for soil sensor (default: 0)",
    )
    parser.add_argument(
        "--soil-dry",
        type=int,
        default=620,
        help="ADC value for dry soil (default: 620)",
    )
    parser.add_argument(
        "--soil-wet",
        type=int,
        default=280,
        help="ADC value for wet soil (default: 280)",
    )

    # Station identification
    parser.add_argument(
        "--device-id",
        type=str,
        default="",
        help="Unique device identifier (default: hostname)",
    )
    parser.add_argument(
        "--location",
        type=str,
        default="indoor-grow-room",
        help="Physical location label",
    )

    # Storage
    parser.add_argument(
        "--db-path", type=str, default="", help="Path to SQLite database file"
    )
    parser.add_argument(
        "--api-endpoint",
        type=str,
        default="",
        help="Remote API URL to POST readings to",
    )
    parser.add_argument(
        "--api-token", type=str, default="", help="Bearer token for the remote API"
    )

    # Diagnostics
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Enable DEBUG-level logging"
    )

    return parser.parse_args()


# ---------------------------------------------------------------------------
def run_loop(collector: DataCollector, interval: int) -> None:
    """Continuous collection loop — exits on signal or KeyboardInterrupt."""
    global _SHUTDOWN
    logger.info("Starting collection loop — interval=%d s  (Ctrl-C to stop)", interval)

    while not _SHUTDOWN:
        try:
            payload = collector.collect()
            logger.info("Reading stored. DB row id=%s", payload.get("_db_row_id"))
        except Exception as exc:
            logger.error("Unexpected error during collection: %s", exc, exc_info=True)

        # Sleep in short chunks so we can react to signals quickly
        elapsed = 0
        while elapsed < interval and not _SHUTDOWN:
            time.sleep(1)
            elapsed += 1

    logger.info("Loop exited cleanly.")


# ---------------------------------------------------------------------------
def main() -> None:
    args = parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    cfg = build_config(args)
    logger.info("Device ID : %s", cfg.device_id)
    logger.info("Location  : %s", cfg.location)
    logger.info("DB path   : %s", cfg.db_path or "(default)")
    logger.info("API       : %s", cfg.api_endpoint or "(disabled)")

    with DataCollector(cfg) as collector:
        if args.once:
            payload = collector.collect()
            # Pretty-print the JSON payload for inspection
            print(
                json.dumps(
                    {k: v for k, v in payload.items() if not k.startswith("_")},
                    indent=2,
                    default=str,
                )
            )
        else:
            run_loop(collector, args.interval)


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    main()
