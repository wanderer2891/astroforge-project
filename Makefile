# make        build
# make run    build, then run in QEMU (Ctrl+C to quit)
# make clean  delete the build output
#
# This calls the FreeRTOS demo's own Makefile and adds our sim/ files to it.
# The demo finds our main_blinky.c through the symlink in its folder.

DEMO ?= $(HOME)/DEV/rtos/FreeRTOS/FreeRTOS/Demo/CORTEX_MPS2_QEMU_IAR_GCC

HERE  := $(CURDIR)
BUILD := $(DEMO)/build/gcc

all:
	@test "$$(readlink -f $(DEMO)/main_blinky.c)" = "$$(readlink -f $(HERE)/main_blinky.c)" || \
		{ echo "The demo does not use this folder's main_blinky.c yet. Run: ./setup_link.sh"; exit 1; }
	CFLAGS="-I$(HERE)/sim" VPATH="$(HERE)/sim" \
	SOURCE_FILES="$(notdir $(wildcard $(HERE)/sim/*.c))" \
	$(MAKE) -C $(BUILD)

# -icount ties QEMU's clock to the instructions it executes (32 ns each, close
# to the real 25 MHz part), so the times we print don't depend on the PC's speed.
# align=on makes one emulated second last one real second.
run: all
	qemu-system-arm -icount shift=5,align=on -machine mps2-an385 -cpu cortex-m3 -display none -monitor none \
		-serial stdio -kernel $(BUILD)/output/RTOSDemo.out

clean:
	$(MAKE) -C $(BUILD) clean

.PHONY: all run clean
