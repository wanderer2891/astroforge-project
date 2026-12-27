# AstroForge drill bank

How to use: read each question, say your answer out loud, then read the model answer. **Bold words** are the ones the panel listens for. Grouped by slide.

---

## A. Architecture (slide 3)

**A1. Why an MCU and not embedded Linux for this controller?**
Hard **10 ms deadlines** and **microsecond interrupt latency**, **boots in milliseconds**, and a **small codebase** you can verify. It must keep running **when Linux crashes or reboots**. Linux stays on the flight computer for the mission.

**A2. Where does guidance and navigation run? Why not here?**
On the **flight computer**. **Fault containment**: a GNC bug or reboot must not take down power and thermal. Different needs too: GNC wants floating point and frequent updates, the controller wants small, rarely changed code. (Tiny spacecraft sometimes merge them; then you separate them with an **MPU** and priorities.)

**A3. What did you assume?**
One controller MCU, a separate Linux flight computer, a BMS that reports state of charge, eFuse-type load switches with a fault pin and current sense.

---

## B. Interfaces (slide 4)

**B1. IRQ vs ISR?**
**IRQ** = the hardware's **request** (doorbell), a signal from a peripheral to the NVIC. **ISR** = the short **function** the CPU runs in response (opening the door). Tasks never send IRQs.

**B2. Push vs pull buses?**
**Pull** (SPI, I2C): **the MCU drives the clock**, so a device can't send unasked; read when you decide, polling is fine. **Push** (UART, CAN, Ethernet): the **sender decides** when bytes arrive, so you need an **interrupt or DMA into a buffer**, or data is lost.

**B3. Polling vs IRQ vs DMA: when each?**
**Polling**: slow or tiny transfers (30 RTDs at 1 Hz). **IRQ per byte**: low-rate push data (debug UART). **DMA**: large or frequent blocks; hardware moves the bytes, **one interrupt per block or message**.

**B4. Why SPI and not I2C for the IMU?**
**I2C would work, but** SPI is the better fit: a read takes **~10 µs vs ~340 µs**, so less jitter; the IMU gets **its own bus**; **no clock stretching or stuck-SDA** failure. I2C stays for slow housekeeping sensors.

**B5. How do you read the IMU at 100 Hz?**
The IMU's **data-ready pin** raises an interrupt, the ISR gives a semaphore, the IMU task does a **12-byte burst** read (~10.6 µs at 10 MHz), pushes the sample into a **queue of 10**; the average task runs **every 100 ms**. **No math in the ISR.**

**B6. How do you read 30 RTDs?**
A **1 Hz thermal task polls** a **24-bit ADC over SPI** through a **30-channel mux**. Each reading = **value + status** (OK, open, short, out of range). A bad sensor is **excluded** from heater control, which uses its **twin** or a safe default.

**B7. Why not the MCU's built-in ADC for the RTDs?**
A PT100 changes **0.385 mV per °C** at 1 mA. A 12-bit ADC on 3.3 V has **0.8 mV steps ≈ 2 °C**, too coarse. A 24-bit external ADC, **ratiometric** against a reference resistor, so current drift cancels.

**B8. How do heaters avoid chattering?**
**Hysteresis**: on at 5 °C, off at 10 °C. The thermal task **requests** the heater from the power manager; it never flips the switch itself.

**B9. Why UDP and not TCP to the flight computer?**
Small, periodic messages on one cable between two known boxes. TCP adds RAM, latency and failure modes (stalled connection after reboot). I add what I need myself: **sequence number, length, CRC, and an ACK** for commands. Telemetry is fire-and-forget: the next packet replaces a lost one.

**B10. How do you know a command arrived intact, once?**
**CRC = intact. Sequence number = only once** (a duplicate passes CRC). **ACK = it arrived.** Then **range-check** the values before acting.

**B11. Why CRC-16, not 8 or 32?**
Commands are **short**, it's the **CCSDS** telecommand convention, and 2 bytes give **1-in-65,536** random misses and catch **every burst up to 16 bits**. **CRC-32 for the firmware image.** A CRC is **not security**.

**B12. UART receive without losing bytes?**
**DMA into a circular buffer + IDLE-line interrupt**: the CPU wakes **once per message**. Message boundaries come from the protocol's **length + CRC**, not the DMA count.

**B13. What is RS-422?**
An **electrical standard, not a protocol**: **differential pairs**, good over long cables and in noise, usually carrying UART framing. RS-485 is the half-duplex multi-drop cousin.

**B14. Why CAN for the BMS?**
Robust shared bus: **hardware CRC, ACK, auto-retransmit, bus-off** isolates a broken node; **ID-based priority** so a battery alarm wins arbitration; hardware **ID filters**. Fits periodic battery state + urgent alarms.

---

## C. Tasks (slide 5)

**C1. Why is the power manager the highest priority when the IMU is faster?**
(Task priority = who gets the CPU first when both are ready.) "**Either order meets the deadlines**, since the CPU load is low. I put the power manager on top so **no bug or overload elsewhere can ever delay a safety action**. It **runs for microseconds**, so the IMU **still meets its 10 ms deadline**. The **eFuse handles the microsecond protection in hardware**."

**C2. What goes in an ISR?**
The minimum: **clear the flag, grab the data or note the event, give a semaphore, leave.** No blocking, no malloc, no printf, no math.

**C3. Why no heap?**
Fragmentation, unpredictable timing, out-of-memory at runtime. Everything **allocated statically at boot**.

**C4. How do you know a task is close to overflowing its stack?**
**High-water marks** (stack painted with a pattern at boot), reported in telemetry; FreeRTOS stack-overflow hook.

---

## D. Ownership (slide 6)

**D1. Three tasks want to switch loads. Why not a mutex?**
**Single owner**: only the power manager writes switch state; others send **requests through a queue** ("who asked + why"). **No lock to forget, no priority inversion**, every change logged in **one place**, and the owner can **refuse** (mode rules).

**D2. What is priority inversion?**
Low task holds a lock, high task waits, a **medium task preempts the low one**, so high waits on medium. **Mars Pathfinder 1997**. Fix: **priority-inheritance mutex** or no shared lock (single owner). Your demo: **240 ms wait with a binary semaphore vs 40 ms with a mutex**.

**D3. Mutex vs semaphore?**
**Mutex = ownership + priority inheritance**, for mutual exclusion. **Binary semaphore = signal** (ISR to task), no owner.

---

## E. Modes (slide 7)

**E1. Walk me through the modes.**
**Nominal** (>40%) all loads. **Power save** (<40% or BMS warning) shed class 3 payload. **Survival** (<25% or BMS alarm) class 0 only. **Safe** (flight computer silent 60 s): fixed load set, **beacon**. Thresholds are example values from the power budget.

**E2. How do you avoid bouncing between modes?**
**Hysteresis**: step back up only **10 points above** the threshold.

**E3. Ground commands a shed load on during survival. What happens?**
**Refused** unless it carries an **explicit override**. **Survival wins.**

---

## F. Faults (slide 8)

**F1. A load switch reports overcurrent.**
**Clamp, Ring, Own, Retry, Report.** eFuse clamps in µs; FAULT interrupt; power manager turns it off and marks FAULTED; retry up to 3, then latch off until ground clears; all in telemetry. Below the trip point: the **10 Hz current check** catches it after N samples.

**F2. How does your watchdog work?**
A **hardware countdown that reboots the chip if nobody feeds it** ("feed" = put the countdown back to full; also called "kick" or "reset the watchdog"). Feeding is a **condition problem, not a timing problem**: **only the lowest-priority task** feeds it, **only if every task reported "I'm alive"** this cycle. **Never from a timer interrupt**: it would feed unconditionally, so a frozen task would never cause a reboot. **Reboot cause in the first telemetry packet.**

**F3. The IMU stops responding.**
**Missed data-ready** (or identical samples) → flag **invalid** in telemetry → **re-initialize** the IMU (check WHO_AM_I) → if it stays dead, report and keep the rest running.

**F4. The flight computer goes silent.**
No command or heartbeat for **60 s** → **Safe mode**: known load set, **beacon** so the ground can see us. (AstroForge's own Odin lesson: be observable and recoverable.)

**F5. Reset loop?**
**Boot counter** in RAM that survives reset; after **3 quick resets**, boot the **golden image** in safe mode.

---

## G. Flash / OTA (slide 9)

**G1. Walk me through a software update.**
**Upload** in chunks (seq + CRC + ACK) into the **inactive slot** → **verify** CRC-32 + **signature** → mark **trial**, reboot → new image must **confirm healthy within 60 s**, else **roll back**.

**G2. Power is lost halfway through.**
Safe: the running slot is **never erased**, and the boot metadata is **written last in one small record**, so a half-written slot is never selected.

**G3. Why a signature and not just a CRC?**
A CRC catches **accidents**; anyone can recompute it. A **signature** proves the image came from us.

---

## H. Rust and testing (slide 10)

**H1. How does your design map to Rust?**
**Single owner → ownership**: the power manager owns the switch table, others hold only a **channel sender**; misuse **doesn't compile**. Tasks → **Embassy** (async, interrupt-driven) or **RTIC** (priority tasks, **compile-time checked locks**). Drivers → **embedded-hal traits**, so the IMU driver runs on a **mock in host tests**.

**H2. Have you used Rust?**
"Not in production. I work in C. What draws me is that the rules I enforce by convention in C, single owner and no shared mutable state, become **compile errors** in Rust."

**H3. How would you test this?**
**Host unit tests** (parser, CRC, mode machine, heater logic, hardware mocked), **fault injection** (bad CRC, dead IMU, stuck RTD, short, BMS silence, power loss mid-update), **timing on target** (WCET, CPU load, stack marks), then **hardware in the loop**.
