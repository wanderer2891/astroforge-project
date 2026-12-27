# Ethernet: introduction

**First question: who decides when data moves? The sender. Ethernet is a PUSH link.**
The flight computer sends a command when it wants. We must be ready.

**Where we use it:** commands from the flight computer to our controller, and telemetry back.

## The idea: sending letters
You put data in an envelope, write an address on it, and send it. In fact there are three envelopes, one inside the other:

```
Ethernet frame   "to this network card"          + CRC-32
  IP packet      "to this computer"
    UDP          "to this program" (the port)
      our data   the command or the telemetry
```

You don't build the outer envelopes yourself. A library called an **IP stack** (for example lwIP) does it. Your code gives it some bytes, an address and a port.

## The parts
| Part | Job | Like... |
|---|---|---|
| **PHY** (a chip) | Turns bits into electrical signals on the cable | The RS-422 or CAN transceiver |
| **MAC** (in the MCU) | Sends and receives frames, checks the CRC-32, copies frames to memory with its own DMA | The I2C hardware |
| **IP stack** (software) | Opens the envelopes | |
| **Our tasks** | Use the command, send the telemetry | Your IMU task |

![Ethernet path](ethernet_path.png)

There's no separate clock wire in the cable. The receiving PHY finds the timing in the signal itself.

**Speed:** 100 Mbit/s is common on an MCU. One frame carries up to 1500 bytes. Compare: CAN carries 8 bytes, at 1 Mbit/s maximum.

## What our code does
1. A frame arrives. The MAC checks it and its DMA copies it into memory.
2. The MAC raises an **interrupt**, which wakes the IP stack task.
3. The IP stack gives our command task the bytes.
4. The command task checks them, then acts.

It's the same pattern as CAN and UART: **hardware receives, interrupt, task**. Only the size changes.

## UDP or TCP?
- **UDP** sends one message and forgets it. It's simple and fast, but a message can be lost, and nobody tells you.
- **TCP** keeps a connection and sends lost data again. It needs more memory and adds delays.

We choose UDP, and add only what we need for commands:

| We add | It answers |
|---|---|
| **CRC** | Is the message intact? |
| **Sequence number** | Have I already executed this one? |
| **ACK** message | Did it arrive? If there's no ACK, the sender sends it again |

Telemetry needs no ACK: if one packet is lost, the next one replaces it.

## When it fails
- **A frame is corrupted:** the MAC drops it without telling anyone. The missing ACK reveals it.
- **The flight computer goes silent:** as with CAN, we need our own timeout. After 60 s without a message, the controller goes to Safe mode.

## For the panel
> "Commands and telemetry go over UDP. The Ethernet hardware receives by DMA and raises an interrupt, and a task does the work. For commands I add a sequence number, a CRC and an ACK. For telemetry I don't, because the next packet replaces a lost one."
