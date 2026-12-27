# I2C and SPI cheat sheet (IMU read example)

Example used everywhere: IMU at I2C address **0x68**, accelerometer data starting at register **0x3B**.
Diagrams come from `protocol_timing.py` (run `python protocol_timing.py`, needs `pip install matplotlib`).

## Rules that apply to both buses

- **The clock belongs to the MCU** (the controller). It pulses once per bit: low for the first half of the bit, high for the second half.
- **Data changes only while the clock is LOW.** The receiver **samples it while the clock is HIGH** (the black dots in the diagrams).
- **Bytes go MSB first, always 8 bits.** Leading zeros are sent: 0x3B is sent as `00111011`.
- **Who does what:**
  - The MCU's **I2C/SPI peripheral** (hardware) toggles the pins and generates the clock, START and STOP.
  - The **driver** (your C code) writes the peripheral's registers ("send START", "send this byte") and checks its status flags.
  - The **RTOS** only decides which task runs the driver and when.

## I2C

**Wires:** 2 shared by every chip. **SCL** is the clock (MCU, 100 or 400 kHz). **SDA** is data, in both directions.
**Electrical:** open-drain with pull-up resistors. A chip can only pull a line LOW. When nobody pulls, the line is HIGH.

**Addressing:** each chip has a fixed 7-bit address. The address byte on the wire is `7 address bits + R/W bit`.
- **W = 0, R = 1.** So 0x68+W = 0xD0 and 0x68+R = 0xD1.
- The protocol fixes the address format because every chip must decode it. The bytes after it are read only by the chip that ACKed, and the chip's datasheet defines them. A register number is usually 1 byte, or 2 bytes for big EEPROM/flash.

**START and STOP are not bits.** They are the only times SDA may change while SCL is HIGH:
- **START (S):** SDA falls while SCL is high.
- **Repeated START (Sr):** the same thing, without a STOP first. It turns the bus from writing to reading.
- **STOP (P):** SDA rises while SCL is high.

**ACK/NACK:** one bit on the 9th clock after every byte.
- The sender releases SDA after its 8th bit.
- **ACK = 0:** the receiver pulls SDA low.
- **NACK = 1:** nobody pulls, so the pull-up keeps it high. **NACK is the default.**
- When the MCU writes, the target ACKs. When the MCU reads, the MCU ACKs each byte and **NACKs only the last one**.

**Read of 6 bytes from 0x3B (shorthand):**
```
S | 0x68+W | A | 0x3B | A | Sr | 0x68+R | A | D0 A | D1 A | D2 A | D3 A | D4 A | D5 N | P
```
Diagrams: `i2c_1_zoom_start_address_ack.png` (close-up), `i2c_2_full_read.png` (2-byte read).

**Failures and what the driver does:**
- **Dead or unplugged chip:** nobody ACKs the address. The peripheral sets its "address NACK" flag within microseconds. The driver sends STOP and returns `I2C_ERR_NACK`. See `i2c_3_dead_imu_nack.png`.
- **Chip stuck holding SDA low:** the transfer never finishes. Driver timeout (around 1 ms), then reset the peripheral, toggle SCL about 9 times to free the chip, and return `I2C_ERR_TIMEOUT`.
- **Retries and fault declaration belong to the task, not the driver.** Mark the sample invalid, count consecutive failures, and declare a fault after N. One possible recovery is asking the power manager to power-cycle the chip.
- Panel line: *"The driver never blocks forever. It fails fast on a NACK, times out on a stuck bus, and returns an error code. The task decides on retries and fault declaration."*

## SPI

**Wires:** 4. **SCLK** is the clock (MCU, 1 to 50 MHz). **MOSI** carries MCU to chip. **MISO** carries chip to MCU. **CS** (chip select) is **one wire per chip**, active LOW.
**Electrical:** push-pull, so no pull-ups. That's why it is much faster than I2C.

**Differences from I2C:**
- **No address:** pulling a chip's CS low selects it. 10 chips need 10 CS pins.
- **No ACK:** the chip never confirms anything.
- **Full duplex:** every clock sends 1 bit on MOSI and receives 1 bit on MISO at the same time. To read N bytes, the MCU clocks out N dummy bytes.
- **No START/STOP:** CS low starts a transaction, CS high ends it.

**Modes:** CPOL and CPHA are two separate settings (bits), and the mode number combines them: mode = 2 x CPOL + CPHA.
- **CPOL** (clock polarity) is the clock's idle level: 0 = idles LOW, 1 = idles HIGH.
- **CPHA** (clock phase) is which edge samples the data: 0 = the first edge after CS goes low, 1 = the second edge.

| Mode | CPOL | CPHA | Clock idles | Data sampled on |
|---|---|---|---|---|
| 0 | 0 | 0 | LOW | rising edge |
| 1 | 0 | 1 | LOW | falling edge |
| 2 | 1 | 0 | HIGH | falling edge |
| 3 | 1 | 1 | HIGH | rising edge |

"Idle" means between transfers (CS high). During a transfer the clock toggles in every mode. See `spi_2_modes.png`.

Modes 0 and 3 are the most common, and many IMUs accept both. The chip's datasheet gives its mode, and the MCU's SPI peripheral must be set to match. A mismatch reads every byte shifted by one bit, which looks like plausible garbage, not an error.

**Read of 6 bytes from 0x3B** (typical IMU: the MSB of the first byte is the read bit, so 0x80 | 0x3B = 0xBB; check the datasheet):
```
CS low | MOSI: 0xBB 00 00 00 00 00 00 | MISO: xx D0 D1 D2 D3 D4 D5 | CS high
```
Diagram: `spi_1_full_read.png` (2-byte read).

