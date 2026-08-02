# Wiring Guide — Raspberry Pi 4 Plant Monitor

## Raspberry Pi 4 GPIO Reference (BCM numbering)

```
                    ┌─────────────┐
3.3V Power  [Pin 1] │ ●  ● │ [Pin 2]  5V Power
 GPIO 2 SDA [Pin 3] │ ●  ● │ [Pin 4]  5V Power
 GPIO 3 SCL [Pin 5] │ ●  ● │ [Pin 6]  GND
     GPIO 4 [Pin 7] │ ●  ● │ [Pin 8]  GPIO 14 TX
        GND [Pin 9] │ ●  ● │ [Pin 10] GPIO 15 RX
    GPIO 17 [Pin11] │ ●  ● │ [Pin 12] GPIO 18
    GPIO 27 [Pin13] │ ●  ● │ [Pin 14] GND
    GPIO 22 [Pin15] │ ●  ● │ [Pin 16] GPIO 23
 3.3V Power [Pin17] │ ●  ● │ [Pin 18] GPIO 24
GPIO 10 MOSI[Pin19] │ ●  ● │ [Pin 20] GND
 GPIO  9 MISO[Pin21]│ ●  ● │ [Pin 22] GPIO 25
GPIO 11 SCLK[Pin23] │ ●  ● │ [Pin 24] GPIO  8 CE0
        GND [Pin25] │ ●  ● │ [Pin 26] GPIO  7 CE1
    GPIO  0 [Pin27] │ ●  ● │ [Pin 28] GPIO  1
     GPIO 5 [Pin29] │ ●  ● │ [Pin 30] GND
     GPIO 6 [Pin31] │ ●  ● │ [Pin 32] GPIO 12
    GPIO 13 [Pin33] │ ●  ● │ [Pin 34] GND
    GPIO 19 [Pin35] │ ●  ● │ [Pin 36] GPIO 16
    GPIO 26 [Pin37] │ ●  ● │ [Pin 38] GPIO 20
        GND [Pin39] │ ●  ● │ [Pin 40] GPIO 21
                    └─────────────┘
```

---

## Sensor 1 — DHT22 (Temperature + Humidity)

**Protocol:** Single-wire digital  
**Operating Voltage:** 3.3V or 5V  
**Pins on sensor:** VCC | DATA | NC | GND (left to right, face-up)

```
DHT22 Pin   →   Raspberry Pi
──────────────────────────────────────────────────────
VCC         →   Pin 1   (3.3V)   [or Pin 2 for 5V]
DATA        →   Pin 7   (GPIO 4, BCM)
GND         →   Pin 9   (GND)

Required: 10kΩ pull-up resistor between DATA and VCC
```

**Breadboard Diagram:**
```
DHT22                         Raspberry Pi
┌──────┐                      ┌──────────┐
│ VCC  │──────────────────────│ 3.3V (1) │
│      │                      │          │
│ DATA │──┬───────────────────│ GPIO4 (7)│
│      │  │                   │          │
│  NC  │  └── 10kΩ ──── VCC  │          │
│      │                      │          │
│ GND  │──────────────────────│ GND  (9) │
└──────┘                      └──────────┘
```

**Note:** The pull-up resistor is critical. Without it the sensor will
not respond. Many breakout boards include this resistor on-board.

---

## Sensor 2 — BH1750FVI (Light Intensity)

**Protocol:** I²C  
**Operating Voltage:** 3.3V  
**I²C Address:** 0x23 (ADDR pin = GND) or 0x5C (ADDR pin = VCC)

```
BH1750 Pin  →   Raspberry Pi
──────────────────────────────────────────────────────
VCC         →   Pin 1   (3.3V)
GND         →   Pin 6   (GND)
SCL         →   Pin 5   (GPIO 3, SCL)
SDA         →   Pin 3   (GPIO 2, SDA)
ADDR        →   Pin 6   (GND)   → I²C address 0x23
```

**Breadboard Diagram:**
```
BH1750                        Raspberry Pi
┌──────┐                      ┌──────────┐
│ VCC  │──────────────────────│ 3.3V (1) │
│ GND  │──────────────────────│ GND  (6) │
│ SCL  │──────────────────────│ SCL  (5) │
│ SDA  │──────────────────────│ SDA  (3) │
│ ADDR │──────────────────────│ GND  (6) │ ← address 0x23
└──────┘                      └──────────┘
```

**Enable I²C on the Pi:**
```bash
sudo raspi-config
# → Interface Options → I2C → Enable

# Verify the sensor is detected:
sudo i2cdetect -y 1
# Should show "23" in the grid
```

---

## Sensor 3 — Capacitive Soil Moisture Sensor + MCP3008 ADC

The capacitive sensor outputs an **analog voltage** (0–3.3V).  
The Raspberry Pi has no analog inputs, so we route the signal through
a **MCP3008** 10-bit SPI ADC.

### MCP3008 Pinout
```
MCP3008 (DIP-16, top view)
    ┌────────┐
CH0 │1    16 │ VDD  (3.3V)
CH1 │2    15 │ VREF (3.3V)
CH2 │3    14 │ AGND (GND)
CH3 │4    13 │ CLK  (SCLK)
CH4 │5    12 │ DOUT (MISO)
CH5 │6    11 │ DIN  (MOSI)
CH6 │7    10 │ CS   (CE0)
CH7 │8     9 │ DGND (GND)
    └────────┘
```

### MCP3008 → Raspberry Pi Connections
```
MCP3008 Pin  →   Raspberry Pi
──────────────────────────────────────────────────────
VDD  (16)    →   Pin 1   (3.3V)
VREF (15)    →   Pin 1   (3.3V)
AGND (14)    →   Pin 25  (GND)
CLK  (13)    →   Pin 23  (GPIO 11, SCLK)
DOUT (12)    →   Pin 21  (GPIO  9, MISO)
DIN  (11)    →   Pin 19  (GPIO 10, MOSI)
CS   (10)    →   Pin 24  (GPIO  8, CE0)
DGND  (9)    →   Pin 25  (GND)
```

### Soil Sensor → MCP3008
```
Soil Sensor Pin  →   MCP3008
──────────────────────────────────────────────────────
VCC              →   3.3V (shared rail)
GND              →   GND  (shared rail)
AOUT (analog)    →   CH0  (pin 1 of MCP3008)
```

**Enable SPI on the Pi:**
```bash
sudo raspi-config
# → Interface Options → SPI → Enable

# Verify SPI devices exist:
ls /dev/spidev*
# Should show /dev/spidev0.0 and /dev/spidev0.1
```

---

## Complete Wiring Summary Table

| Sensor         | Sensor Pin | Pi Physical Pin | Pi BCM GPIO | Notes                      |
|----------------|------------|-----------------|-------------|----------------------------|
| DHT22          | VCC        | Pin 1           | 3.3V        |                            |
| DHT22          | DATA       | Pin 7           | GPIO 4      | + 10kΩ pull-up to 3.3V    |
| DHT22          | GND        | Pin 9           | GND         |                            |
| BH1750         | VCC        | Pin 1           | 3.3V        |                            |
| BH1750         | GND        | Pin 6           | GND         |                            |
| BH1750         | SCL        | Pin 5           | GPIO 3      | I²C clock                 |
| BH1750         | SDA        | Pin 3           | GPIO 2      | I²C data                  |
| BH1750         | ADDR       | Pin 6           | GND         | Sets address to 0x23      |
| MCP3008        | VDD        | Pin 1           | 3.3V        |                            |
| MCP3008        | VREF       | Pin 1           | 3.3V        |                            |
| MCP3008        | AGND       | Pin 25          | GND         |                            |
| MCP3008        | CLK        | Pin 23          | GPIO 11     | SPI clock                 |
| MCP3008        | DOUT       | Pin 21          | GPIO 9      | SPI MISO                  |
| MCP3008        | DIN        | Pin 19          | GPIO 10     | SPI MOSI                  |
| MCP3008        | CS         | Pin 24          | GPIO 8      | SPI CE0                   |
| MCP3008        | DGND       | Pin 25          | GND         |                            |
| Soil Sensor    | VCC        | Pin 1           | 3.3V        |                            |
| Soil Sensor    | GND        | Pin 9           | GND         |                            |
| Soil Sensor    | AOUT       | MCP3008 CH0     | —           | Analog output to ADC      |

---

## Power Budget (3.3V rail)

| Component      | Typical Current |
|----------------|-----------------|
| DHT22          | ~1.5 mA         |
| BH1750         | ~0.12 mA        |
| Capacitive SM  | ~5 mA           |
| MCP3008        | ~0.5 mA         |
| **Total**      | **~7.1 mA**     |

The Raspberry Pi 4's 3.3V regulator can supply up to 500 mA — well
within budget for this sensor set.
