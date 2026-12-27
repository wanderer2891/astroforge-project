# Run FreeRTOS on an emulated Cortex-M (WSL setup guide)

Dec 19, 2026 · @Julien

**Goal:** run real FreeRTOS firmware, built for an Arm Cortex-M3, inside QEMU on your PC, first a hello-world (blinky) and then a TCP/IP demo over an emulated Ethernet chip. Everything below runs inside **WSL (Ubuntu)**. I ran every command on Ubuntu 24.04 on 2026-12-19 and both demos worked.

**Versions tested:** arm-none-eabi-gcc 13.2.1 (Ubuntu package), QEMU 8.2.2 (Ubuntu package), FreeRTOS main branch (kernel V11.3.3). Latest tagged FreeRTOS bundle is 202411.00; using the GitHub main branch is fine.

## Step 0. Check WSL

In PowerShell: `wsl -l -v`. You want an Ubuntu distro at VERSION 2. If you have none: `wsl --install -d Ubuntu-24.04`, then reboot.

Open the Ubuntu terminal for everything below.

## Step 1. Install the toolchain and emulator (about 5 minutes)

```bash
sudo apt update
sudo apt install -y gcc-arm-none-eabi gdb-multiarch qemu-system-arm make git python3
```

Check:

```bash
arm-none-eabi-gcc --version     # 13.2.1 or newer
qemu-system-arm --version       # 8.x or newer
qemu-system-arm -M help | grep mps2
```

The last command should list `mps2-an385` (Cortex-M3), `mps2-an386` (Cortex-M4), `mps2-an500` (Cortex-M7) and `mps2-an505` (Cortex-M33). The FreeRTOS demos target **mps2-an385**.

If you prefer Arm’s own toolchain over the Ubuntu one, download the “AArch32 bare-metal target (arm-none-eabi)” Linux x86\_64 tarball from [Arm GNU Toolchain downloads](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads) and add its `bin` folder to your PATH. Not required.

## Step 2. Get FreeRTOS (about 1 GB with submodules)

Keep it in your WSL home, not under /mnt/c, because builds on the Windows drive are much slower.

```bash
mkdir -p ~/DEV/rtos && cd ~/DEV/rtos
git clone https://github.com/FreeRTOS/FreeRTOS.git --recurse-submodules --depth 1
```

The `--recurse-submodules` part matters. Without it the build fails with `trcRecorder.h: No such file or directory` (that’s the trace recorder submodule) and the network demo has no TCP stack.

## Step 3. Hello world: the blinky demo

```bash
cd ~/DEV/rtos/FreeRTOS/FreeRTOS/Demo/CORTEX_MPS2_QEMU_IAR_GCC/build/gcc
make -j8
qemu-system-arm -machine mps2-an385 -cpu cortex-m3 \
  -kernel output/RTOSDemo.out \
  -monitor none -nographic -serial stdio
```

**What you should see:** a line `Message received from task` printed once per second. One task sends to a queue and another receives and prints. Stop QEMU with **Ctrl+A then X**.

The binary is about 23 KB of code, which is a useful talking point: it would fit any STM32.

**Try next:** in `../../main.c`, set `mainCREATE_SIMPLE_BLINKY_DEMO_ONLY` to `0` and rebuild. That runs the full kernel test suite (queues, semaphores, timers, stream buffers) and reports pass/fail.

## Step 4. Networking: FreeRTOS+TCP over emulated Ethernet

This demo uses QEMU’s emulated **LAN9118** Ethernet chip and the FreeRTOS+TCP stack. The firmware is a TCP echo *client*: it connects out to an echo server on your PC, sends data, and checks the reply. That’s the same shape as the AstroForge command/telemetry link.

**4a. Change the port so you don’t need sudo.** Port 7 (the default) needs root on Linux. Switch it to 7000:

```bash
cd ~/DEV/rtos/FreeRTOS/FreeRTOS-Plus/Demo/FreeRTOS_Plus_TCP_Echo_Qemu_mps2
sed -i 's/#define echoECHO_PORT\s*( 7 )/#define echoECHO_PORT ( 7000 )/' TCPEchoClient_SingleTasks.c
make -j8
```

Output: `build/freertos_tcp_mps2_demo.axf` (about 80 KB of code).

**4b. Start an echo server** in a second WSL terminal:

```bash
python3 -c "
import socket
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
s.bind(('0.0.0.0',7000)); s.listen(); n=0
while True:
    c,a=s.accept(); n+=1; print('connection',n,a,flush=True)
    while (d:=c.recv(4096)): c.sendall(d)
    c.close()
"
```

**4c. Run the firmware** in the first terminal:

```bash
qemu-system-arm -machine mps2-an385 -cpu cortex-m3 \
  -kernel build/freertos_tcp_mps2_demo.axf \
  -monitor null -semihosting -semihosting-config enable=on,target=native \
  -serial stdio -nographic \
  -netdev user,id=mynet0 -net nic,model=lan9118,netdev=mynet0
```

**What you should see:** the echo server terminal prints `connection 1`, `connection 2`, ... roughly once a second. In my run it reached 18 connections in 20 seconds. The firmware itself prints little to the console, so the server side is where you verify it.

**How the network works:** `-netdev user` is QEMU’s built-in NAT (SLIRP). No admin rights, no TAP adapter. The firmware sees the PC at **10.0.2.2**, which is where the demo’s `configECHO_SERVER_ADDR` already points (in `FreeRTOSConfig.h`). Limitation: your PC can’t open connections *into* the firmware unless you add a port forward, e.g. `-netdev user,id=mynet0,hostfwd=udp::5000-:5000`. You’d need that later for a ground station sending commands to the MCU.

## Step 5. Debugging with GDB (optional but worth knowing)

Add `-s -S` to either QEMU command line. QEMU then waits for a debugger on port 1234. In another terminal:

```bash
gdb-multiarch -q build/freertos_tcp_mps2_demo.axf
(gdb) target remote :1234
(gdb) break main
(gdb) continue
```

Build with `make DEBUG=1` for the network demo to get symbols without optimisation. To capture Ethernet traffic for Wireshark, add `-object filter-dump,id=dump,netdev=mynet0,file=/tmp/qemu_net.pcap` to the QEMU command.

VS Code with the **WSL** and **Cortex-Debug** extensions gives you a graphical version of this.

## Step 6 (optional). Renode, for a model of a real STM32 board

QEMU’s MPS2 is an Arm reference board, not a part you’d fly. Renode (Antmicro) models real MCUs such as the STM32F746 and STM32H7, with their UART, I2C, SPI and Ethernet peripherals, and lets you script fake sensors and write automated tests. Latest release is **1.17.1**.

- Download: the Linux portable package (or the Windows .msi) from [Renode releases on GitHub](https://github.com/renode/renode/releases).
- Docs: [renode.readthedocs.io](https://renode.readthedocs.io).
- Try a bundled demo: `renode` then, in its monitor, `start @scripts/single-node/stm32f746.resc`.

I’d get QEMU working first and look at Renode only if you want to show STM32-specific peripherals in the interview.

## Step 7 (optional). Real hardware

An **STM32 Nucleo-H743ZI2** (Cortex-M7, Ethernet on board, built-in ST-LINK debugger) costs about $30 and is the natural real target for the AstroForge prompt. STM32CubeIDE is free and can generate a FreeRTOS + lwIP project for it.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `trcRecorder.h: No such file or directory` | Submodules missing. In the FreeRTOS folder run `git submodule update --init --recursive` |
| `arm-none-eabi-gcc: command not found` | Step 1 install didn’t finish, or you’re in PowerShell instead of WSL |
| Blinky prints nothing | Check you used `-machine mps2-an385` and `-serial stdio` |
| Echo server never sees a connection | Server must listen on port 7000 in WSL, and the firmware must be rebuilt after the sed edit |
| QEMU won’t quit | Ctrl+A then X. Or `pkill qemu-system-arm` from another terminal |
| Builds are slow | Move the clone out of /mnt/c into your WSL home |

## Sources

- [FreeRTOS MPS2 QEMU demo page](https://www.freertos.org/Documentation/02-Kernel/03-Supported-devices/04-Demos/03-Emulation-and-simulation/QEMU/freertos-on-qemu-mps2-an385-model)
- [FreeRTOS repository](https://github.com/FreeRTOS/FreeRTOS) (Readme\_UserNetworking.md in FreeRTOS-Plus/Demo/FreeRTOS\_Plus\_TCP\_Echo\_Qemu\_mps2)
- [FreeRTOS releases on SourceForge](https://sourceforge.net/projects/freertos/files/FreeRTOS) (202411.00)
- [Renode releases](https://github.com/renode/renode/releases)
- [Arm GNU Toolchain downloads](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads)
