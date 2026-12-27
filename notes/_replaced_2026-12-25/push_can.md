# CAN (push)

**In one sentence:** a shared pair of wires where any node can speak, and the most urgent message always wins.

In our design: the link to the battery system (BMS).

## Who decides when data moves?
**Any node**, as soon as the bus is free. Nobody has to ask the BMS: it announces its state, and it can raise an alarm by itself.

## Wires
- 2 wires shared by everybody, **CANH** and **CANL**, read as a difference (the same noise trick as RS-422).
- A 120 ohm resistor at **each end** of the cable.
- No clock wire. All nodes are set to the same bit rate (up to 1 Mbit/s for classic CAN) and re-synchronize on the edges.
- The MCU contains the CAN **controller**. A separate small chip, the **transceiver**, drives the wires.

## The key idea: 0 beats 1
- **0 is dominant:** a node actively drives it.
- **1 is recessive:** nobody drives.
- If one node sends 0 while another sends 1, the bus reads 0.

You already know this from I2C: a chip pulling SDA low wins over the pull-up.

## Arbitration: two nodes start together
Every frame begins with an **ID**. Each node sends its ID bit by bit and watches the bus. A node that sends 1 but reads 0 has lost: it stops, listens, and retries later.
- **The lowest ID wins**, so a low ID means high priority.
- The winner's frame is not damaged, and no time is lost.

Picture: `can_arbitration.png` (0x123 wins over 0x125).

**The ID names the message, not the destination.** 0x123 means "battery state", not "to node 5". Every node hears every frame, and hardware **filters** keep only the IDs it cares about.

## One frame
```
start | ID (11 bits) | control + length | data (0 to 8 bytes) | CRC | ACK | end
```
A full 8-byte frame is about 111 to 135 bits, so about 0.25 ms at 500 kbit/s.
(The variation comes from **bit stuffing**: after 5 equal bits, the sender inserts an opposite one, to give the receivers an edge to synchronize on.)

## What the hardware does for you
- **CRC** check on every frame.
- **ACK:** any node that received the frame correctly answers. It proves that **somebody** heard it, not that the BMS did.
- **Automatic retransmission** after an error.
- **Bus-off:** a node that keeps causing errors disconnects itself, so that it can't block the others.

## How the MCU receives
Filter -> small hardware FIFO -> interrupt -> the ISR copies the frame into a queue -> a task handles it.
Frames are short and complete, so there are no message boundaries to find, unlike with UART.

## What goes wrong
- **Alone on the bus:** nobody ACKs, so the node keeps retrying. Check the other node, the cable, the termination and the bit rate.
- **BMS goes silent:** CAN reports nothing. A push bus can't tell you that a message **didn't** come, so the task needs a **timeout**: "no battery state for N periods means a fault".

**Panel line:** *"CAN fits the BMS: periodic state plus urgent alarms. The lowest ID wins without destroying the frame, and the hardware handles CRC, ACK, retries and fault isolation. I add a timeout to detect silence."*
