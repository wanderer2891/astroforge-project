# Notes: start here

**For every protocol, ask first: who decides when data moves?**

- **PULL:** our MCU asks, and the device answers. Read when you want.
- **PUSH:** the other side sends when it wants. Always be ready: interrupt or DMA into a buffer.

## Pull: the MCU drives the clock
| Protocol | Clock | Wires | In our design | A dead device gives you | Notes |
|---|---|---|---|---|---|
| **I2C** | MCU (SCL) | 2, shared | Slow housekeeping sensors | A NACK | [PROTOCOLS.md](PROTOCOLS.md), and your own driver in `../main_blinky.c` |
| **SPI** | MCU (SCLK) | 3, plus 1 per chip | IMU, RTD converter | No error: wrong data, often all 0xFF or 0x00 | [PROTOCOLS.md](PROTOCOLS.md) |

An IMU can have a "data ready" wire. It rings a bell to say a sample is waiting, but the MCU still has to ask for the data. It's still pull.

## Push: the sender decides
| Protocol | Clock | Wires | In our design | A dead device gives you | Notes |
|---|---|---|---|---|---|
| **UART** | None: each side has its own, same speed agreed in advance | 1 per direction | Debug port | Silence | [PROTOCOLS.md](PROTOCOLS.md) |
| **CAN** | None: each side has its own, same speed agreed in advance | 2, shared | Battery system (BMS) | Silence | [CAN.md](CAN.md) |
| **Ethernet** | None: the receiver finds it in the signal | Cable with pairs | Flight computer | Silence | [ETHERNET.md](ETHERNET.md) |

**Silence is not an error message.** On a push link, you need your own timeout to notice it.

## Hardware only: not protocols
These describe the **electrical signal**, not the meaning of the bits.

| Name | What it is | Carries |
|---|---|---|
| **RS-422** | Differential pairs, one direction per pair, long cables | Usually UART bytes, so it's push |
| **RS-485** | Like RS-422, but many devices share one pair | Usually UART bytes |
| **RS-232** | Older, one wire per signal, higher voltages | UART bytes |
| **Transceiver, PHY** | The chip between the MCU and the cable | |

Your software sees an ordinary UART with all three RS standards.

## How the bytes reach your code
This is a separate choice from the protocol.

| Method | Use it for | Diagram |
|---|---|---|
| **Polling** | Slow or tiny reads, on a pull bus | |
| **Interrupt** | Something can arrive at any time | [uart_interrupt_timeline.png](uart_interrupt_timeline.png) |
| **DMA** | Many bytes: the hardware copies them, then one interrupt | [dma_vs_irq.png](dma_vs_irq.png), [dma_channels.png](dma_channels.png) |

## All diagrams
| Topic | Files |
|---|---|
| I2C | [start, address, ACK](i2c_1_zoom_start_address_ack.png), [full read](i2c_2_full_read.png), [dead IMU](i2c_3_dead_imu_nack.png) |
| SPI | [full read](spi_1_full_read.png), [modes](spi_2_modes.png), [IMU bus time](imu_spi_duty.png) |
| UART, RS-422 | [frame and pairs](uart_rs422.png), [clock drift](uart_clock_drift.png), [interrupts](uart_interrupt_timeline.png) |
| CAN | [arbitration](can_arbitration.png) |
| Ethernet | [path](ethernet_path.png) |
| Not protocols | [RTD measurement](rtd_adc.png), [load switch](load_switch.png), [watchdog](watchdog_timeline.png) |

## Interview questions
[drill-bank.md](drill-bank.md): section B is about interfaces. B2 is push and pull.
