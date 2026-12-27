# UART (push), and RS-422

**In one sentence:** one wire per direction, no clock wire, and either side can talk at any time.

## Who decides when data moves?
The **sender**. The receiver gets no warning, so it must always be ready to catch bytes.

## How the receiver follows without a clock
Both sides agree on a speed beforehand, for example 115200 baud (8.7 us per bit). Each side uses its own clock.
1. The line rests HIGH.
2. The sender pulls it LOW for one bit: the **start bit**. The receiver synchronizes on that edge.
3. 8 data bits follow, **LSB first** (I2C and SPI usually send MSB first).
4. The line goes HIGH for one bit: the **stop bit**.

So 1 byte costs 10 bits on the wire. The receiver re-synchronizes at every start bit, which is why a small clock difference (about 2 to 3%) is harmless and a big one corrupts data.

Pictures: `uart_rs422.png` (one byte), `uart_clock_drift.png` (what clock error does).

## What UART does not give you
No address, no ACK, no CRC, no message boundaries: only a stream of bytes. Your protocol adds a start marker, a length, a sequence number and a CRC.

## How the MCU receives
**DMA into a circular buffer + IDLE-line interrupt.** The DMA stores the bytes, and the CPU wakes up when the line goes quiet.

## What goes wrong
- **Framing error:** the stop bit is not HIGH. Often a wrong baud rate.
- **Overrun:** a new byte arrived before the previous one was collected. It is lost.

## RS-422 is not another protocol
It is a way to **drive the wires**: each signal travels on two wires (A and B), and the receiver reads the difference, so noise that hits both wires cancels. The bytes are still UART bytes, and your driver code barely changes.
