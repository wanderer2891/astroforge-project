# AstroForge practice project

| File | What it is |
|---|---|
| `main_blinky.c` | The program you are working on. The FreeRTOS demo folder links to it. |
| `steps/` | A clean copy of each exercise. |
| `sim/` | The pretend hardware: I2C bus, SPI bus with DMA, and an IMU chip. |
| `setup_link.sh` | Moved `main_blinky.c` here and left the link behind. |

**Build and run:** `make run` in this folder. Ctrl+C quits.
Running `make` in the demo's own folder won't find the `sim/` files, so use this one.

**Start an exercise:** `cp steps/step1_i2c.c main_blinky.c` (this replaces `main_blinky.c`, so save your work first).

## What is simulated, and what is not
- The driver, FreeRTOS, the timers and the DMA interrupt really run on the emulated Cortex-M3.
- The I2C and SPI buses are C functions that stand in for the peripheral's registers. They stay busy as long as real wires would: 400 kHz for I2C, 10 MHz for SPI.
- Printed times are bus time plus an estimate of CPU time. They are not measurements of real hardware.
- `wire:` lines show what a logic analyzer would show. `[0x68]` in brackets is a byte coming from the IMU.
