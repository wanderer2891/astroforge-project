# Ethernet and UDP (push)

**In one sentence:** the fast link that carries whole packets, where the hardware drops them into memory for you.

In our design: the link to the flight computer (commands in, telemetry out).

## Who decides when data moves?
**Either side, at any time.** The flight computer sends a command when it wants to.

## Three layers, like envelopes inside each other
| Layer | Its job | Address it uses |
|---|---|---|
| **Ethernet** | Carry a frame along the cable | MAC address (6 bytes) |
| **IP** | Identify the computer | IP address, like 192.168.1.10 |
| **UDP** | Identify the program | Port, like 5000 for commands |

Our own message (sequence number, length, data, CRC) sits inside the UDP packet.

## Hardware: PHY and MAC
- **PHY:** a separate chip that turns bits into signals on the cable.
- **MAC:** a peripheral inside the MCU that builds and checks frames. It has **its own DMA**.
- They are connected by a set of pins, often called **RMII**.

Picture: `ethernet_path.png`.

## One frame
```
destination MAC | source MAC | type | data (46 to 1500 bytes) | CRC-32
```
At 100 Mbit/s, the biggest frame takes about 0.12 ms.

## How the MCU receives
1. The PHY and the MAC receive the frame, and the MAC checks its CRC.
2. The MAC's DMA writes it into the next free buffer of a **ring** in RAM.
3. An interrupt wakes the IP stack task (lwIP).
4. The stack removes the envelopes, and gives the data to the task listening on that port.

You write the first configuration and the last step. The library does the middle.

## What goes wrong
- **A damaged frame is thrown away silently.** Ethernet has no ACK and no automatic retry, unlike CAN.
- **The ring is full:** the task was too slow, and new frames are lost.
- **UDP promises nothing:** a packet may be lost, duplicated or out of order.

So we add what we need: a **sequence number** (lost or duplicated?), a **CRC** (intact?) and an **ACK** for commands. Telemetry needs no ACK: the next packet replaces a lost one.

## UDP or TCP?
**TCP** numbers, acknowledges and resends everything, at the cost of memory, delay and a connection to maintain. **UDP** just sends. On one cable between two known boxes, UDP plus our own ACK is simpler.

**Panel line:** *"UDP to the flight computer: small periodic messages on one cable. The MAC's DMA fills a ring, so no byte costs CPU time. I add a sequence number, a CRC, and an ACK for commands."*
