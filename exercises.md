What is simulated: an IMU chip on an I2C bus and on an SPI bus with DMA. You can also unplug the IMU or make it block the I2C bus, to see how your driver reacts. I tested all of this in QEMU here, but not on your PC.

Your first exercise: in main_blinky.c, the function that reads one register is finished. You write imu_read_regs(), which reads 6 registers in a row. Six zeros with status=OK is the correct result for now, and the reason is the next step.

Paste the output here, or any error you get.