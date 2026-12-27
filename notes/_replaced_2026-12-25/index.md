# Notes index

**The first question for any protocol: who decides when the data moves?**

## Pull: the MCU asks
The MCU drives the clock. A chip can't speak unless asked. Your code reads when it wants to.

| Protocol | In our design | Notes | Pictures |
|---|---|---|---|
| **I2C** | Slow housekeeping sensors (and our coding exercise) | [PROTOCOLS.md](PROTOCOLS.md) | [close-up](i2c_1_zoom_start_address_ack.png), [full read](i2c_2_full_read.png), [dead IMU](i2c_3_dead_imu_nack.png) |
| **SPI** | IMU, temperature ADC | [PROTOCOLS.md](PROTOCOLS.md) | [full read](spi_1_full_read.png), [4 modes](spi_2_modes.png), [IMU timing](imu_spi_duty.png) |

## Push: the sender decides
Data arrives at any time. Your code must always be ready: interrupt or DMA into a buffer. Silence is not reported, so you also need a timeout.

| Protocol | In our design | Notes | Pictures |
|---|---|---|---|
| **UART** | Debug console | [push_uart.md](push_uart.md) | [one byte](uart_rs422.png), [clock drift](uart_clock_drift.png) |
| **CAN** | Battery system (BMS) | [push_can.md](push_can.md) | [arbitration](can_arbitration.png) |
| **Ethernet + UDP** | Flight computer | [push_ethernet.md](push_ethernet.md) | [path of a packet](ethernet_path.png) |

## Hardware layer only: how the wires are driven
These are **not** protocols. They don't say what the bytes mean, or who talks when. Something else, usually UART, runs on top.

| Standard | What it is |
|---|---|
| **RS-232** | One wire per signal, larger voltages. Old serial ports. |
| **RS-422** | Two wires per signal (differential pair), one sender. Long cables, noise. |
| **RS-485** | Like RS-422, but several nodes can share the pair, taking turns. |
| **LVDS** | A fast differential pair with a small voltage, for high data rates. |

## Side by side
| | I2C | SPI | UART | CAN | Ethernet + UDP |
|---|---|---|---|---|---|
| Who starts | MCU | MCU | Either side | Any node | Any node |
| Clock wire | Yes | Yes | No | No | No |
| Typical speed | 400 kbit/s | 10 Mbit/s | 115 kbit/s | 500 kbit/s | 100 Mbit/s |
| How to pick who | Address | One CS wire per chip | Only one other side | Message ID + filters | MAC, IP, port |
| ACK in hardware | Yes | No | No | Yes (somebody heard) | No |
| CRC in hardware | No | Usually no | No | Yes | Yes |

## Names to recognize only
You don't need the details. One sentence each is enough.
- **CAN FD:** CAN with up to 64 bytes per frame and a faster data part.
- **SpaceWire:** a fast point-to-point spacecraft link over LVDS pairs. Push.
- **MIL-STD-1553:** an old, very robust aerospace bus, where one bus controller commands everybody else. Pull.

## Everything else
- [drill-bank.md](drill-bank.md): interview questions and answers.
- Design pictures: [DMA channels](dma_channels.png), [temperature sensors and heaters](rtd_adc.png), [load switch](load_switch.png), [watchdog](watchdog_timeline.png).
- [FreeRTOS setup guide](<Run FreeRTOS on an emulated Cortex-M (WSL setup guide).md>).
- `protocol_timing.py`: draws the I2C and SPI pictures.

## Careful with two of these
- **dma_channels.png** shows the flight computer on UART and a 6-byte IMU buffer. The current design uses Ethernet, and 12 bytes (drill-bank B5 and B9). The idea it shows, one DMA channel per stream, is still right.
- **The setup guide, step 3:** the demo's `main_blinky.c` now links to this project. To build it, use `make run` in `~/DEV/astroforge-project`, not `make` in the demo folder.
