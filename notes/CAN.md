# CAN: introduction

**First question: who decides when data moves? The sender. CAN is a PUSH bus.**
Your controller doesn't ask. Messages arrive when another device sends them.

**Where we use it:** the battery system (BMS) sends its state to our controller.

## The idea: a group conversation
I2C is a phone call: the MCU calls one chip, and the chip answers.
CAN is a group conversation: everyone is on the same two wires, anyone may speak, and everyone hears everything.

| | I2C | CAN |
|---|---|---|
| Who starts? | Only the MCU | Any device |
| Who listens? | The chip that was called | Everybody |
| What does the ID mean? | **Which chip** (0x68 = the IMU) | **What the message is about** (0x123 = battery state) |
| Clock wire? | Yes, SCL | No. Each device has its own clock, set to the same speed |

## Wires
Two wires, **CANH** and **CANL**. The receiver looks at the difference between them, so noise that hits both wires cancels (same trick as RS-422). A 120 ohm resistor sits at each end of the cable.

On the board: the **CAN controller** (usually inside the MCU) builds the messages, and a small **transceiver** chip drives the wires.

## One message
```
start | ID (11 bits) | length | data (0 to 8 bytes) | CRC | ACK | end
```
- **ID:** what the message is about, and also its priority.
- **Data:** 8 bytes maximum in classic CAN. Enough for voltage, current and temperature.
- **CRC:** the hardware checks that nothing was corrupted.
- **ACK:** at least one device received the message correctly. It doesn't tell you **which** one.

At 500 kbit/s, one 8-byte message takes about a quarter of a millisecond.

## Two devices speak at the same time
This is the famous part of CAN, called **arbitration**.
1. Both send their ID, bit by bit, and both listen to the wires.
2. A 0 wins over a 1.
3. The device that sent 1 but hears 0 has lost. It stops and tries again later.
4. The winner's message isn't damaged and loses no time.

**So the lowest ID wins.** Give the battery alarm a low ID, and it goes before routine messages.

![CAN arbitration](can_arbitration.png)

## What our code does
Data can arrive at any time, so we must always be ready:
1. The CAN hardware receives the message and checks its CRC.
2. A hardware **filter** keeps only the IDs we care about.
3. The hardware raises an **interrupt**. The ISR puts the message in a queue.
4. A task wakes up and uses it.

## When it fails
| Problem | What happens |
|---|---|
| Message corrupted | The hardware sends it again by itself |
| One device is broken and disturbs the bus | After too many errors, it disconnects itself. This is called **bus-off** |
| The BMS goes silent | Nobody tells us. **We need our own timeout:** no battery message for N periods means the data is stale |

The last row is the difference with your I2C driver. On a pull bus, a dead device gives you a NACK. **On a push bus, a dead device gives you silence**, so you must measure the silence.

## For the panel
> "I use CAN for the battery system because the bus has hardware error checking, automatic retransmission, and priority by ID, so a battery alarm goes first. It's a push bus, so I receive by interrupt into a queue, and I use a timeout to detect a silent BMS."
