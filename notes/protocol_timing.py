"""
I2C and SPI timing diagrams for an IMU read (address 0x68, register 0x3B).

Run:  python protocol_timing.py        (needs matplotlib:  pip install matplotlib)
Writes PNGs next to this script:
  i2c_1_zoom_start_address_ack.png   START + address byte + W bit + ACK, close up
  i2c_2_full_read.png                full 2-byte read: S, 0x68+W, A, 0x3B, A, Sr, 0x68+R, A, D0, A, D1, N, P
  i2c_3_dead_imu_nack.png            nobody ACKs the address -> NACK -> STOP
  spi_1_full_read.png                same read over SPI (mode 0)
  spi_2_modes.png                    the 4 SPI modes (CPOL, CPHA) side by side
  uart_rs422.png                     UART 8N1 frame for 'A', and the same frame on RS-422 (differential)
  uart_clock_drift.png               same wire, receiver clock 0%, 3%, 8% slow: where the samples land
  uart_interrupt_timeline.png        bytes arriving, ISR filling a RAM ring buffer, UART task draining it
  dma_channels.png                   each device: own wire, own peripheral, own DMA channel, own RAM buffer
  imu_spi_duty.png                   100 Hz IMU on 10 MHz SPI: a 10.6 us burst every 10 ms
  rtd_adc.png                        30 RTDs: mux + 24-bit ADC chain, and heater hysteresis
  load_switch.png                    one load switch (EN, I_sense, FAULT) and a short-circuit timeline
  ethernet_path.png                  PHY -> MAC+DMA -> lwIP -> command / telemetry tasks
  can_arbitration.png                two CAN nodes collide; lower ID wins bit by bit
  dma_vs_irq.png                     same 16-byte packet: one interrupt per byte vs DMA + one interrupt

Conventions (both buses):
  * one bit = 1 time unit; the clock is LOW in the first half and HIGH in the second half
  * data changes only while the clock is LOW, and is sampled (black dot) while the clock is HIGH
  * SDA colour = who drives the line: blue = MCU (controller), orange = IMU (target),
    grey = nobody (released, the pull-up resistor holds it HIGH)
"""
import os
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

MCU, IMU, NOBODY = "#1f6fd1", "#e07b00", "#9a9a9a"
HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = 0.12  # how long after the clock falls the data line changes


def bits_of(value, n=8):
    """MSB first, like I2C and SPI send them."""
    return [(value >> (n - 1 - i)) & 1 for i in range(n)]


class I2CTrace:
    """Builds the SCL and SDA waveforms step by step."""

    def __init__(self):
        self.t = 0.0
        self.scl = [(0.0, 1)]
        self.sda = [(0.0, 1, NOBODY)]          # (time, level, who drives from here on)
        self.samples = []                       # (time, level)
        self.labels = []                        # (t0, t1, text, colour, row)
        self.notes = []                         # (time, text)

    def _scl(self, t, v): self.scl.append((t, v))
    def _sda(self, t, v, who): self.sda.append((t, v, who))

    def idle(self, length=1.0):
        self.t += length

    def start(self, repeated=False):
        t = self.t
        if repeated:
            # SCL is low after the last ACK: release SDA high, raise SCL, then pull SDA low while SCL is high
            self._scl(t, 0)
            self._sda(t + EDGE, 1, NOBODY)
            self._scl(t + 0.5, 1)
            self._sda(t + 1.0, 0, MCU)
            self.labels.append((t, t + 1.5, "Sr", MCU, 0))
            self.notes.append((t + 1.0, "repeated START:\nSDA falls while\nSCL is HIGH"))
            self.t += 1.5
        else:
            # bus idle (both high), SDA falls while SCL is high
            self._sda(t + 0.5, 0, MCU)
            self.labels.append((t, t + 1.0, "S", MCU, 0))
            self.notes.append((t + 0.5, "START:\nSDA falls while\nSCL is HIGH"))
            self.t += 1.0

    def bit(self, level, who):
        t = self.t
        self._scl(t, 0)                          # clock falls
        self._sda(t + EDGE, level, who)          # data changes while clock is low
        self._scl(t + 0.5, 1)                    # clock rises
        self.samples.append((t + 0.75, level))   # receiver samples while clock is high
        self.t += 1.0

    def byte(self, value, who, text, n=8):
        t0 = self.t
        for b in bits_of(value, n):
            self.bit(b, who)
        self.labels.append((t0, self.t, text, who, 0))

    def ack(self, who, nack=False):
        t0 = self.t
        if nack:
            self.bit(1, who)    # NACK = nobody pulls: line stays high
            self.labels.append((t0, self.t, "N", who, 0))
        else:
            self.bit(0, who)    # ACK = receiver pulls SDA low
            self.labels.append((t0, self.t, "A", who, 0))

    def stop(self):
        t = self.t
        self._scl(t, 0)
        self._sda(t + EDGE, 0, MCU)
        self._scl(t + 0.5, 1)
        self._sda(t + 0.8, 1, NOBODY)
        self.labels.append((t, t + 1.0, "P", MCU, 0))
        self.notes.append((t + 0.8, "STOP:\nSDA rises while\nSCL is HIGH"))
        self.t += 1.0


def step_xy(points, t_end):
    xs, ys = [], []
    for i, p in enumerate(points):
        t, v = p[0], p[1]
        nxt = points[i + 1][0] if i + 1 < len(points) else t_end
        xs += [t, nxt]
        ys += [v, v]
    return xs, ys


def draw_i2c(tr, title, fname, width_per_unit=0.42, extra_notes=()):
    t_end = tr.t + 1.0
    fig, ax = plt.subplots(figsize=(max(10, t_end * width_per_unit), 5.2))
    y_scl, y_sda, amp = 3.0, 0.0, 1.0

    # SCL
    xs, ys = step_xy(tr.scl, t_end)
    ax.plot(xs, [y_scl + v * amp for v in ys], color="black", lw=2)
    # SDA, coloured by driver
    for i, (t, v, who) in enumerate(tr.sda):
        nxt = tr.sda[i + 1][0] if i + 1 < len(tr.sda) else t_end
        ls = "--" if who == NOBODY else "-"
        ax.plot([t, nxt], [y_sda + v * amp] * 2, color=who, lw=2.5, ls=ls)
        if i + 1 < len(tr.sda) and tr.sda[i + 1][1] != v:
            ax.plot([nxt, nxt], [y_sda, y_sda + amp], color=tr.sda[i + 1][2], lw=2.5)
    # sample points
    for t, v in tr.samples:
        ax.plot(t, y_sda + v * amp, "o", color="black", ms=4, zorder=5)
        ax.axvline(t, color="#dddddd", lw=0.6, zorder=0)
    # bit values under SDA
    for t, v in tr.samples:
        ax.text(t, y_sda - 0.35, str(v), ha="center", va="top", fontsize=8, family="monospace")
    # field labels above SDA
    for t0, t1, text, who, _ in tr.labels:
        ax.annotate("", xy=(t0 + 0.05, y_sda + 1.45), xytext=(t1 - 0.05, y_sda + 1.45),
                    arrowprops=dict(arrowstyle="<->", color=who, lw=1.2))
        ax.text((t0 + t1) / 2, y_sda + 1.6, text, ha="center", va="bottom", fontsize=9,
                color=who, fontweight="bold")
    # START / STOP notes
    for note in list(tr.notes) + list(extra_notes):
        t, text = note[0], note[1]
        tx = note[2] if len(note) > 2 else t   # optional x position for the text
        ax.annotate(text, xy=(t, y_sda + 0.5), xytext=(tx, -2.3), ha="center", va="top", fontsize=8,
                    arrowprops=dict(arrowstyle="->", color="#555555", lw=0.8))

    ax.set_yticks([y_scl + 0.5, y_sda + 0.5])
    ax.set_yticklabels(["SCL\n(clock, MCU)", "SDA\n(data)"], fontsize=10)
    ax.set_ylim(-4.0, 4.4)
    ax.set_xlim(-0.3, t_end)
    ax.set_xlabel("time (1 unit = 1 bit = 1 SCL period; 2.5 us at 400 kHz)")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_title(title, fontsize=12, loc="left")
    legend = [Line2D([0], [0], color=MCU, lw=2.5, label="SDA driven by MCU (controller)"),
              Line2D([0], [0], color=IMU, lw=2.5, label="SDA driven by IMU (target)"),
              Line2D([0], [0], color=NOBODY, lw=2.5, ls="--", label="nobody drives: pull-up holds it HIGH"),
              Line2D([0], [0], marker="o", color="black", lw=0, ms=5, label="receiver samples SDA (SCL high)")]
    ax.legend(handles=legend, loc="upper center", fontsize=8, ncol=4, frameon=False,
              bbox_to_anchor=(0.5, -0.12))
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, fname), dpi=130)
    plt.close(fig)
    print("wrote", fname)


def i2c_zoom():
    tr = I2CTrace()
    tr.idle()
    tr.start()
    tr.byte(0x68, MCU, "address 0x68 = 1101000 (7 bits)", n=7)
    t0 = tr.t
    tr.bit(0, MCU)
    tr.labels.append((t0, tr.t, "W=0", MCU, 0))
    tr.ack(IMU)
    tr.idle(0.5)
    notes = [(t0 + 1.5, "9th clock: MCU has let go of SDA.\nIMU pulls it LOW = ACK\n(if nobody pulled, it would stay HIGH = NACK)"),
             (4.12, "SDA changes only\nwhile SCL is LOW")]
    draw_i2c(tr, "I2C close-up: START, 7-bit address, W bit, ACK  (W = 0, R = 1)",
             "i2c_1_zoom_start_address_ack.png", width_per_unit=1.0, extra_notes=notes)


def i2c_full():
    tr = I2CTrace()
    tr.idle()
    tr.start()
    tr.byte(0x68 << 1 | 0, MCU, "0x68 + W  (0xD0)")
    tr.ack(IMU)
    tr.byte(0x3B, MCU, "register 0x3B")
    tr.ack(IMU)
    tr.start(repeated=True)
    tr.byte(0x68 << 1 | 1, MCU, "0x68 + R  (0xD1)")
    tr.ack(IMU)
    tr.byte(0x12, IMU, "D0 = 0x12 (from IMU)")
    tr.ack(MCU)
    tr.byte(0x34, IMU, "D1 = 0x34 (from IMU)")
    tr.ack(MCU, nack=True)
    tr.stop()
    tr.idle()
    draw_i2c(tr, "I2C read of 2 bytes from register 0x3B:  S | 0x68+W | A | 0x3B | A | Sr | 0x68+R | A | D0 | A | D1 | N | P"
                 "   (a 6-byte read just repeats 'Dn | A' four more times)",
             "i2c_2_full_read.png")


def i2c_dead():
    tr = I2CTrace()
    tr.idle()
    tr.start()
    tr.byte(0x68 << 1 | 0, MCU, "0x68 + W")
    t0 = tr.t
    tr.ack(NOBODY, nack=True)
    tr.stop()
    tr.idle()
    notes = [(t0 + 0.75, "nobody pulls SDA:\nNACK. Peripheral sets\nits 'address NACK' flag,\ndriver sends STOP and\nreturns I2C_ERR_NACK", t0 - 2.5)]
    draw_i2c(tr, "I2C, IMU dead or unplugged: the address is never ACKed", "i2c_3_dead_imu_nack.png",
             width_per_unit=0.8, extra_notes=notes)


def spi_full():
    # SPI mode 0: SCLK idles LOW, data changes on the falling edge, sampled on the rising edge.
    cmd = 0x80 | 0x3B           # read bit (MSB) = 1  -> 0xBB
    mosi_bytes = [(cmd, "0xBB = read bit + 0x3B"), (0x00, "dummy 0x00"), (0x00, "dummy 0x00")]
    miso_bytes = [(None, "don't care"), (0x12, "D0 = 0x12"), (0x34, "D1 = 0x34")]
    nbits = 8 * len(mosi_bytes)
    t_cs_low, t_first = 0.5, 1.0
    t_last = t_first + nbits
    t_end = t_last + 1.5

    fig, ax = plt.subplots(figsize=(max(10, t_end * 0.42), 6.6))
    Y = {"CS": 7.6, "SCLK": 5.4, "MOSI": 2.8, "MISO": 0.0}

    ax.plot([-0.3, t_cs_low, t_cs_low, t_last + 0.5, t_last + 0.5, t_end],
            [Y["CS"] + 1, Y["CS"] + 1, Y["CS"], Y["CS"], Y["CS"] + 1, Y["CS"] + 1], color=MCU, lw=2)
    ax.text(t_cs_low, Y["CS"] + 1.15, "CS LOW selects the IMU", fontsize=8, color=MCU)
    ax.text(t_last + 0.5, Y["CS"] + 1.15, "CS HIGH ends it", fontsize=8, color=MCU)

    xs, ys = [-0.3], [0]
    for i in range(nbits):
        t = t_first + i
        xs += [t, t + 0.5, t + 0.5, t + 1.0, t + 1.0]
        ys += [0, 0, 1, 1, 0]
    xs.append(t_end); ys.append(0)
    ax.plot(xs, [Y["SCLK"] + v for v in ys], color="black", lw=2)

    def data_line(y, byte_list, who):
        level, t = None, t_first
        for value, text in byte_list:
            t0 = t
            if value is None:
                ax.fill_between([t, t + 8], y, y + 1, color="#eeeeee", hatch="xx", edgecolor="#bbbbbb", lw=0)
                t += 8
            else:
                for b in bits_of(value):
                    if level is not None and level != b:
                        ax.plot([t, t], [y, y + 1], color=who, lw=2.5)
                    ax.plot([t, t + 1], [y + b] * 2, color=who, lw=2.5)
                    ax.plot(t + 0.5, y + b, "o", color="black", ms=4, zorder=5)
                    ax.text(t + 0.5, y - 0.3, str(b), ha="center", va="top", fontsize=8, family="monospace")
                    level, t = b, t + 1
            ax.annotate("", xy=(t0 + 0.05, y + 1.35), xytext=(t - 0.05, y + 1.35),
                        arrowprops=dict(arrowstyle="<->", color=who, lw=1.2))
            ax.text((t0 + t) / 2, y + 1.45, text, ha="center", va="bottom", fontsize=9,
                    color=who, fontweight="bold")
        # hi-Z outside the transaction
        ax.plot([-0.3, t_first], [y + 0.5] * 2, color=NOBODY, lw=1.5, ls=":")
        ax.plot([t, t_end], [y + 0.5] * 2, color=NOBODY, lw=1.5, ls=":")

    data_line(Y["MOSI"], mosi_bytes, MCU)
    data_line(Y["MISO"], miso_bytes, IMU)
    for i in range(nbits):
        ax.axvline(t_first + i + 0.5, color="#dddddd", lw=0.6, zorder=0)

    ax.set_yticks([Y[k] + 0.5 for k in Y])
    ax.set_yticklabels(["CS (chip select,\none wire per chip)", "SCLK\n(clock, MCU)",
                        "MOSI\n(MCU -> IMU)", "MISO\n(IMU -> MCU)"], fontsize=9)
    ax.set_ylim(-1.0, 9.4)
    ax.set_xlim(-0.3, t_end)
    ax.set_xlabel("time (1 unit = 1 bit = 1 SCLK period; 0.1 us at 10 MHz)")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_title("SPI (mode 0) read of 2 bytes from register 0x3B: no address, no ACK, "
                 "one bit out on MOSI and one bit in on MISO every clock", fontsize=11, loc="left")
    legend = [Line2D([0], [0], color=MCU, lw=2.5, label="driven by MCU"),
              Line2D([0], [0], color=IMU, lw=2.5, label="driven by IMU"),
              Line2D([0], [0], color=NOBODY, lw=1.5, ls=":", label="not driven (high impedance)"),
              Line2D([0], [0], marker="o", color="black", lw=0, ms=5, label="sampled on SCLK rising edge")]
    ax.legend(handles=legend, loc="lower right", fontsize=8, ncol=4, frameon=False, bbox_to_anchor=(1.0, -0.14))
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "spi_1_full_read.png"), dpi=130)
    plt.close(fig)
    print("wrote spi_1_full_read.png")


def spi_modes():
    """The 4 SPI modes: same data bits, different clock idle level (CPOL) and sampling edge (CPHA)."""
    data = [1, 0, 1, 1]
    fig, axes = plt.subplots(4, 1, figsize=(10, 9), sharex=True)
    for mode, ax in enumerate(axes):
        cpol, cpha = mode >> 1, mode & 1
        idle, active = cpol, 1 - cpol
        # CS low from t=0.5 to t=len(data)+1.0; clock pulses for bits 1..N
        t_end = len(data) + 2.0
        xs, ys = [-0.5, 1.0], [idle, idle]
        for i in range(len(data)):
            t = 1.0 + i
            xs += [t, t + 0.5, t + 0.5, t + 1.0]
            ys += [active, active, idle, idle]
        xs.append(t_end); ys.append(idle)
        ax.plot(xs, [2.2 + y for y in ys], color="black", lw=2)
        ax.plot([-0.5, 0.5, 0.5, len(data) + 1.5, len(data) + 1.5, t_end],
                [5.0, 5.0, 4.0, 4.0, 5.0, 5.0], color=MCU, lw=1.5)
        # data line: CPHA=0 -> data valid before the 1st edge, sampled on 1st edge (t+0);
        #            CPHA=1 -> data changes on 1st edge, sampled on 2nd edge (t+0.5)
        level = None
        for i, b in enumerate(data):
            t0 = (0.5 + i) if cpha == 0 else (1.0 + i)
            if level is not None and level != b:
                ax.plot([t0, t0], [0, 1], color=MCU, lw=2.5)
            ax.plot([t0, t0 + 1], [b, b], color=MCU, lw=2.5)
            ts = 1.0 + i + (0.5 if cpha else 0.0)
            ax.plot(ts, b, "o", color="black", ms=5, zorder=5)
            ax.axvline(ts, color="#cccccc", lw=0.8, zorder=0)
            ax.text(t0 + 0.5, -0.45, str(b), ha="center", fontsize=8, family="monospace")
            level = b
        edge = ("rising" if cpol == 0 else "falling") if cpha == 0 else ("falling" if cpol == 0 else "rising")
        ax.set_title(f"Mode {mode}:  CPOL={cpol} (clock idles {'LOW' if cpol == 0 else 'HIGH'} while CS is high), "
                     f"CPHA={cpha} (sample on the {'1st' if cpha == 0 else '2nd'} edge = {edge})",
                     fontsize=10, loc="left")
        ax.set_yticks([4.5, 2.7, 0.5]); ax.set_yticklabels(["CS", "SCLK", "MOSI"])
        ax.set_ylim(-0.9, 5.4)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
    axes[-1].set_xlabel("time (bits); black dot = receiver samples the data line")
    fig.suptitle("SPI modes: the clock toggles during the transfer in every mode. "
                 "CPOL only sets where it rests between transfers.", fontsize=11)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "spi_2_modes.png"), dpi=130)
    plt.close(fig)
    print("wrote spi_2_modes.png")


def uart_rs422():
    """UART frame for 'A' (0x41) at 8N1, then the same frame carried on an RS-422 differential pair."""
    import math
    value = 0x41
    data = [(value >> i) & 1 for i in range(8)]          # UART sends LSB FIRST (unlike I2C and SPI)
    frame = [("idle", 1)] * 2 + [("start", 0)] + [(f"D{i}", b) for i, b in enumerate(data)] + [("stop", 1)] + [("idle", 1)] * 2
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8.5), gridspec_kw={"height_ratios": [1, 1.4]})

    # --- UART (logic level, single wire TX -> RX) ---
    xs, ys = [], []
    for i, (_, b) in enumerate(frame):
        xs += [i, i + 1]; ys += [b, b]
    ax1.plot(xs, ys, color=MCU, lw=2.5)
    for i, (name, b) in enumerate(frame):
        colour = {"start": "#c0392b", "stop": "#27ae60", "idle": NOBODY}.get(name, MCU)
        ax1.text(i + 0.5, 1.25, name, ha="center", fontsize=9, color=colour, fontweight="bold")
        if name.startswith("D") or name in ("start", "stop"):
            ax1.plot(i + 0.5, b, "o", color="black", ms=5, zorder=5)
            ax1.axvline(i + 0.5, color="#dddddd", lw=0.6, zorder=0)
            ax1.text(i + 0.5, -0.35, str(b), ha="center", fontsize=9, family="monospace")
    ax1.annotate("receiver sees the falling edge of the start bit,\nwaits 1.5 bit times, then samples\nthe middle of every bit (black dots)",
                 xy=(2, 0.5), xytext=(4.2, -1.25), fontsize=8, ha="center",
                 arrowprops=dict(arrowstyle="->", color="#555555", lw=0.8))
    ax1.set_title("UART, 8N1, sending 'A' = 0x41 = 0100 0001.  No clock wire: both sides agree on the baud rate "
                  "(115200 baud = 8.7 us per bit).  Data goes LSB first.", fontsize=10, loc="left")
    ax1.set_yticks([0, 1]); ax1.set_yticklabels(["0 (low)", "1 (high)"])
    ax1.set_ylim(-1.6, 1.6); ax1.set_xlim(0, len(frame))
    ax1.set_xlabel("time (bit periods)")
    for sp in ("top", "right"):
        ax1.spines[sp].set_visible(False)

    # --- RS-422: same frame, differential pair A/B, with common-mode noise ---
    n = 600
    t = [len(frame) * k / n for k in range(n)]
    def bit_at(x):
        return frame[min(int(x), len(frame) - 1)][1]
    noise = [1.2 * math.exp(-((x - 7.3) ** 2) / 0.05) + 0.6 * math.sin(2 * math.pi * x / 3.1) for x in t]
    a = [2.5 + (1.0 if bit_at(x) else -1.0) + nz for x, nz in zip(t, noise)]
    b = [2.5 - (1.0 if bit_at(x) else -1.0) + nz for x, nz in zip(t, noise)]
    d = [ai - bi for ai, bi in zip(a, b)]
    ax2.plot(t, a, color="#8e44ad", lw=1.8, label="line A (volts)")
    ax2.plot(t, b, color="#16a085", lw=1.8, label="line B (volts)")
    ax2.plot(t, [x - 4.0 for x in d], color="black", lw=2.2, label="receiver output = A - B (shifted down to fit)")
    ax2.annotate("noise spike hits A and B equally...", xy=(7.3, 4.6), xytext=(9.5, 6.2), fontsize=8,
                 arrowprops=dict(arrowstyle="->", color="#555555", lw=0.8))
    ax2.annotate("...and cancels in A - B: the bits are clean", xy=(7.3, -6.0), xytext=(5.0, -4.0), fontsize=8, ha="left",
                 arrowprops=dict(arrowstyle="->", color="#555555", lw=0.8))
    ax2.set_title("RS-422: the same UART frame, sent as a differential pair. The receiver reads A - B, "
                  "so noise that hits both wires cancels.  Up to ~1200 m, 10 Mbit/s.", fontsize=10, loc="left")
    ax2.set_ylim(-7.0, 7.0); ax2.set_xlim(0, len(frame))
    ax2.set_xlabel("time (bit periods)")
    ax2.legend(loc="upper left", fontsize=8, frameon=False, ncol=3)
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "uart_rs422.png"), dpi=130)
    plt.close(fig)
    print("wrote uart_rs422.png")


def uart_clock_drift():
    """One wire, two clocks: the SENDER's clock sets where the edges are, the RECEIVER's clock sets where it samples."""
    byte = 0x41
    one = [0] + [(byte >> i) & 1 for i in range(8)] + [1]            # start, D0..D7 (LSB first), stop
    line = [1] + one + one + [1]                                       # idle, 'A', 'A' back to back, idle
    names = ["start"] + [f"D{i}" for i in range(8)] + ["stop"]
    cases = [(0.00, "receiver clock matches the sender"),
             (0.03, "receiver clock 3% slow: dots drift right, but still land inside the right bits"),
             (0.08, "receiver clock 8% slow: dots drift out of their bits -> wrong data, stop bit reads 0 = FRAMING ERROR")]
    fig, axes = plt.subplots(len(cases), 1, figsize=(13, 9), sharex=True)
    for ax, (err, title) in zip(axes, cases):
        xs, ys = [], []
        for i, b in enumerate(line):
            xs += [i, i + 1]; ys += [b, b]
        ax.plot(xs, ys, color=MCU, lw=2.5)
        for i in range(len(line)):
            ax.axvline(i, color="#eeeeee", lw=0.8, zorder=0)
        for f in range(2):                                             # two frames
            t_start = 1 + 10 * f                                       # receiver re-syncs on THIS falling edge
            ax.axvline(t_start, color="#c0392b", lw=1.2, ls="--")
            got = []
            for k in range(10):
                ts = t_start + (k + 0.5) * (1 + err)                   # receiver's idea of "middle of bit k"
                idx = min(int(ts), len(line) - 1)
                v = line[idx]
                right = (idx == t_start + k)
                ax.plot(ts, v, "o", color="black" if right else "#c0392b", ms=6, zorder=5)
                if f == 0:
                    ax.text(t_start + k + 0.5, 1.3, names[k], ha="center", fontsize=8, color="#555555")
                got.append(v)
            data = sum(b << i for i, b in enumerate(got[1:9]))
            if got[9] == 0:
                verdict = "FRAMING ERROR (detected)"
            elif data != byte:
                verdict = "data WRONG, and nothing flags it"
            else:
                verdict = "OK"
            ax.text(t_start + 5, -0.55, f"receiver decodes 0x{data:02X}, stop bit = {got[9]}  ->  {verdict}",
                    ha="center", fontsize=9, color="black" if (data == byte and got[9] == 1) else "#c0392b")
        ax.set_title(title, fontsize=10, loc="left")
        ax.set_yticks([0, 1]); ax.set_ylim(-0.9, 1.6)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axes[-1].set_xlabel("time in the SENDER's bit periods.  Blue = the one wire (what the sender's clock put on it).\n"
                        "Dots = where the RECEIVER's clock samples (red = wrong bit).  Red dashed = start-bit edge, where the receiver re-syncs.")
    fig.suptitle("UART: one wire, two clocks. Sending 'A' (0x41) twice, back to back.", fontsize=12)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "uart_clock_drift.png"), dpi=130)
    plt.close(fig)
    print("wrote uart_clock_drift.png")


def uart_interrupt_timeline():
    """UART bytes arriving every 87 us, an ISR grabbing each one into a RAM ring buffer, the UART task draining it later."""
    from matplotlib.patches import Patch
    byte_us = 1e6 * 10 / 115200                     # 10 bits per byte at 115200 baud = 86.8 us
    isr_draw = 12.0                                 # a real ISR takes ~3 us; drawn wider so it is visible
    drain_at, drain_len = 900.0, 40.0               # the UART task finally gets the CPU at 0.9 ms
    t_end = 1200.0
    arrivals = [byte_us * (k + 1) for k in range(int(t_end / byte_us))]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 6.8), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})

    # row 1: who is using the CPU
    y_wire, y_cpu = 2.0, 0.0
    for t in arrivals:
        ax1.plot([t, t], [y_wire, y_wire + 0.6], color=IMU, lw=2)
        ax1.annotate("", xy=(t, y_cpu + 1.0), xytext=(t, y_wire), arrowprops=dict(arrowstyle="->", color="#c0392b", lw=0.8))
    ax1.text(5, y_wire + 0.8, "UART wire: one byte finishes every 87 us (115200 baud), whenever the GPS/radio wants",
             fontsize=9, color=IMU)
    ax1.broken_barh([(0, t_end)], (y_cpu, 1), color="#cfe0f5")
    ax1.broken_barh([(drain_at, drain_len)], (y_cpu, 1), color="#27ae60")
    for t in arrivals:
        ax1.broken_barh([(t, isr_draw)], (y_cpu, 1), color="#c0392b")
    ax1.text(5, y_cpu - 0.55, "Each byte raises an interrupt: the CPU pauses whatever task is running, runs the ISR (~3 us: copy the byte "
             "into the RAM ring buffer, return),\nthen resumes the task exactly where it was. The UART task runs later, when the scheduler "
             "gives it the CPU, and reads the whole batch.", fontsize=9)
    ax1.legend(handles=[Patch(color="#cfe0f5", label="thermal task (has the CPU)"),
                        Patch(color="#c0392b", label="UART ISR (drawn wider than real)"),
                        Patch(color="#27ae60", label="UART task: reads the batch")],
               loc="upper right", fontsize=8, ncol=3, frameon=False, bbox_to_anchor=(1.0, 1.12))
    ax1.set_yticks([y_cpu + 0.5, y_wire + 0.3]); ax1.set_yticklabels(["CPU", "UART RX"])
    ax1.set_ylim(-1.4, 3.2)
    for sp in ("top", "right", "left"):
        ax1.spines[sp].set_visible(False)
    ax1.set_title("UART receive with an interrupt", fontsize=11, loc="left")

    # row 2: ring buffer fill level (+1 at each byte, back to 0 when the task finishes reading)
    events = sorted([(t, "+") for t in arrivals] + [(drain_at + drain_len, "0")])
    xs, ys, level = [0.0], [0], 0
    for t, kind in events:
        xs.append(t); ys.append(level)
        level = level + 1 if kind == "+" else 0
        xs.append(t); ys.append(level)
    xs.append(t_end); ys.append(level)
    ax2.plot(xs, ys, color="#8e44ad", lw=2.2)
    ax2.axvspan(drain_at, drain_at + drain_len, color="#27ae60", alpha=0.2)
    ax2.text(drain_at - 10, max(ys) + 0.5, "UART task empties the buffer", ha="right", fontsize=9, color="#27ae60")
    ax2.set_ylabel("bytes waiting in\nRAM ring buffer")
    ax2.set_xlabel("time (us)")
    ax2.set_ylim(0, max(ys) + 2)
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "uart_interrupt_timeline.png"), dpi=130)
    plt.close(fig)
    print("wrote uart_interrupt_timeline.png")


def dma_vs_irq():
    """Same 16-byte UART packet received two ways: one interrupt per byte, or DMA + one interrupt at the end."""
    n, byte_us, isr_us = 16, 87.0, 4.0          # 115200 baud -> ~87 us per byte; ISR cost ~4 us each
    arrivals = [byte_us * (i + 1) for i in range(n)]
    t_end = arrivals[-1] + 120
    fig, axes = plt.subplots(2, 1, figsize=(13, 5.6), sharex=True)
    rows = [("CPU", 2.0), ("DMA engine", 1.0), ("UART RX\nbyte done", 0.0)]

    def frame(ax, title):
        ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
        ax.set_yticks([y for _, y in rows]); ax.set_yticklabels([r for r, _ in rows])
        ax.set_ylim(-0.6, 2.6)
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
        for t in arrivals:
            ax.plot([t, t], [-0.25, 0.25], color=IMU, lw=2)
        # background: the CPU runs task code whenever it is not in an ISR
        ax.broken_barh([(0, t_end)], (1.75, 0.5), color="#d5e8d4")

    # top: interrupt per byte
    ax = axes[0]
    frame(ax, "A) Interrupt per byte: the CPU is interrupted 16 times (ISR copies 1 byte into the ring buffer each time)")
    ax.broken_barh([(t, isr_us * 3) for t in arrivals], (1.75, 0.5), color="#c0392b")
    ax.text(arrivals[0], 2.45, "ISR", color="#c0392b", fontsize=9)
    ax.text(t_end - 5, 1.0, "DMA unused", ha="right", va="center", color=NOBODY, fontsize=9)

    # bottom: DMA
    ax = axes[1]
    frame(ax, "B) DMA: the DMA engine copies each byte UART -> RAM; the CPU gets ONE interrupt when 16 bytes are in")
    ax.broken_barh([(t, isr_us * 0.8) for t in arrivals], (0.75, 0.5), color=MCU)
    ax.text(arrivals[0], 1.35, "copy 1 byte (no CPU)", color=MCU, fontsize=9)
    ax.broken_barh([(arrivals[-1] + 2, isr_us * 3)], (1.75, 0.5), color="#c0392b")
    ax.annotate("transfer-complete IRQ\n-> give semaphore to UART task", xy=(arrivals[-1] + 6, 2.25),
                xytext=(arrivals[-1] - 330, 2.55), fontsize=9, color="#c0392b",
                arrowprops=dict(arrowstyle="->", color="#c0392b"))
    ax.set_xlabel("time (us)   [115200 baud: one byte every ~87 us]")
    ax.legend(handles=[Line2D([0], [0], color="#d5e8d4", lw=8, label="CPU free for tasks"),
                       Line2D([0], [0], color="#c0392b", lw=8, label="CPU in an ISR"),
                       Line2D([0], [0], color=IMU, lw=2, label="a byte finished arriving")],
              loc="lower left", fontsize=8, frameon=False, ncol=3, bbox_to_anchor=(0, -0.55))
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "dma_vs_irq.png"), dpi=130)
    plt.close(fig)
    print("wrote dma_vs_irq.png")



def dma_channels():
    """Each peripheral has its own DMA channel and its own RAM buffer: streams never meet."""
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(12, 5.2))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6.2); ax.axis("off")

    def box(x, y, w, h, text, fc, ec="#333", fs=10):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=fc, ec=ec, lw=1.5))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)

    def arrow(x0, y0, x1, y1, c="#333"):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", color=c, lw=1.8))

    ax.add_patch(FancyBboxPatch((2.4, 0.3), 9.3, 5.4, boxstyle="round,pad=0.05", fc="#f7f7f7", ec="#999", lw=1, ls="--"))
    ax.text(2.6, 5.45, "our MCU (power & thermal controller)", fontsize=10, color="#666")
    lanes = [("IMU", "SPI1", "DMA ch 3", "imu_buf[13]", IMU, 4.2),
             ("Flight computer", "Ethernet MAC", "the MAC's own DMA", "frame ring", MCU, 2.3),
             ("Debug console", "UART1", "(IRQ per byte)", "ring_buf[64]", NOBODY, 0.7)]
    for dev, per, dma, buf, c, y in lanes:
        box(0.1, y, 1.9, 0.8, dev, "white", c)
        arrow(2.0, y + 0.4, 2.8, y + 0.4, c)
        box(2.8, y, 1.6, 0.8, per + "\nperipheral", "#eaf1fb", fs=9)
        arrow(4.4, y + 0.4, 5.3, y + 0.4, c)
        box(5.3, y, 1.9, 0.8, dma, "#e8f6e8")
        arrow(7.2, y + 0.4, 8.1, y + 0.4, c)
        box(8.1, y, 1.9, 0.8, buf + "\n(RAM)", "#fdf2e3")
    box(10.3, 1.6, 1.3, 2.9, "CPU\n(tasks)", "#d5e8d4")
    ax.text(6.0, 5.95, "One wire per device -> one peripheral -> its own DMA channel -> its own buffer. The streams never meet.",
            ha="center", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "dma_channels.png"), dpi=130)
    plt.close(fig)
    print("wrote dma_channels.png")



def imu_spi_duty():
    """100 Hz IMU over 10 MHz SPI: a 10.6 us burst every 10 ms. The bus is idle 99.9% of the time."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 5.4), gridspec_kw={"height_ratios": [1, 1]})
    # top: 100 ms window, ms scale
    for k in range(10):
        t = 10 * k + 2
        ax1.broken_barh([(t, 0.25)], (0.6, 0.8), color=IMU)     # drawn 0.25 ms wide so it is visible (real: 0.0106 ms)
        ax1.text(t + 0.1, 1.55, f"read {k + 1}", ha="center", fontsize=8, color=IMU)
    ax1.broken_barh([(99, 0.8)], (-0.6, 0.8), color="#27ae60")
    ax1.text(98.5, -0.2, "average task\n(10 samples)", ha="right", va="center", fontsize=9, color="#27ae60")
    ax1.set_yticks([1, -0.2]); ax1.set_yticklabels(["SPI bus\n(IMU reads)", "10 Hz task"])
    ax1.set_xlim(0, 101); ax1.set_ylim(-1, 2.1)
    ax1.set_xlabel("time (ms)   one 10 Hz period = 100 ms = 10 reads, 10 ms apart")
    ax1.set_title("Zoomed out: 10 reads per 100 ms. Each orange tick is drawn much wider than reality so you can see it.",
                  loc="left", fontsize=10, fontweight="bold")
    # bottom: zoom on one read, us scale
    ax2.broken_barh([(0, 0.8)], (0.6, 0.8), color=MCU)
    ax2.text(0.4, 1.55, "addr\n0.8 us", ha="center", fontsize=8, color=MCU)
    ax2.broken_barh([(0.8, 9.6)], (0.6, 0.8), color=IMU)
    ax2.text(5.6, 1.0, "12 data bytes = 96 bits x 0.1 us = 9.6 us", ha="center", va="center", fontsize=9, color="white")
    ax2.annotate("", xy=(0, 0.3), xytext=(10.6, 0.3), arrowprops=dict(arrowstyle="<->"))
    ax2.text(5.3, 0.05, "~10.6 us at 10 MHz (0.1 us per bit)", ha="center", fontsize=9)
    ax2.text(19.5, 1.0, "...bus silent for the next ~9,989 us...\n(CPU runs other tasks)", ha="right", va="center",
             fontsize=10, color=NOBODY)
    ax2.set_yticks([1]); ax2.set_yticklabels(["SPI bus"])
    ax2.set_xlim(-0.5, 20); ax2.set_ylim(-0.3, 2.1)
    ax2.set_xlabel("time (us)   zoom on ONE read")
    ax2.set_title("Zoomed in: one read is a 10.6 us burst. 10.6 us / 10,000 us = bus busy ~0.1% of the time.",
                  loc="left", fontsize=10, fontweight="bold")
    for ax in (ax1, ax2):
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "imu_spi_duty.png"), dpi=130)
    plt.close(fig)
    print("wrote imu_spi_duty.png")



def rtd_adc():
    """30 RTDs: signal chain (left) and heater control with hysteresis (right)."""
    from matplotlib.patches import FancyBboxPatch
    import math
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14, 5.2), gridspec_kw={"width_ratios": [1.25, 1]})
    ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis("off")

    def box(x, y, w, h, text, fc, fs=9):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=fc, ec="#333", lw=1.3))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)

    def arrow(x0, y0, x1, y1, label="", c="#333"):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", color=c, lw=1.6))
        if label:
            ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.18, label, ha="center", fontsize=8, color=c)

    for i, y in enumerate([4.6, 3.9, 3.2]):
        box(0.1, y, 1.3, 0.5, f"RTD {i + 1}  (PT100)", "#fdf2e3", 8)
        arrow(1.4, y + 0.25, 2.3, 3.4 - 0.0 + (i - 1) * 0.2)
    ax.text(0.75, 2.75, "...", ha="center", fontsize=14)
    box(0.1, 1.9, 1.3, 0.5, "RTD 30", "#fdf2e3", 8)
    arrow(1.4, 2.15, 2.3, 3.0)
    box(2.3, 2.5, 1.6, 1.8, "analog\nmux\n(pick 1 of 30)", "#eaf1fb")
    box(4.4, 2.5, 2.2, 1.8, "external ADC\n24-bit, ratiometric\n(excitation current\n+ ref resistor)", "#e8f6e8")
    arrow(3.9, 3.4, 4.4, 3.4)
    box(7.3, 2.5, 2.4, 1.8, "MCU\nthermal task\n(1 Hz)", "#d5e8d4")
    arrow(6.6, 3.4, 7.3, 3.4, "SPI", MCU)
    arrow(7.3, 2.9, 3.1, 2.5 - 0.0, "", NOBODY)
    ax.text(5.1, 1.95, "mux select (GPIO or ADC register)", fontsize=8, color=NOBODY, ha="center")
    ax.text(5.0, 1.2, "PT100: 100 ohm at 0 C, +0.385 ohm per C.\nAt 1 mA that is 0.385 mV per C.\n"
            "A 12-bit MCU ADC on 3.3 V: 0.8 mV per step = ~2 C per step -> too coarse.\n"
            "So: 24-bit external ADC (or an amplifier) and ratiometric reference.",
            ha="center", va="top", fontsize=8.5)
    ax.set_title("Reading 30 RTDs once per second", loc="left", fontsize=11, fontweight="bold")

    # right: hysteresis
    t = [i * 1.0 for i in range(0, 241)]
    temp, heater, T, on = [], [], 12.0, False
    for k in t:
        if T <= 5.0: on = True
        if T >= 10.0: on = False
        T += (0.12 if on else -0.06) + 0.01 * math.sin(k / 7)
        temp.append(T); heater.append(on)
    ax2.plot(t, temp, color=IMU, lw=2, label="battery temperature (C)")
    ax2.axhline(10, color="#c0392b", ls="--", lw=1); ax2.text(242, 10, "OFF at 10 C", va="center", fontsize=8, color="#c0392b")
    ax2.axhline(5, color=MCU, ls="--", lw=1); ax2.text(242, 5, "ON at 5 C", va="center", fontsize=8, color=MCU)
    ax2.fill_between(t, 0, [2.5 if h else 0 for h in heater], step="post", color="#27ae60", alpha=0.35, label="heater ON")
    ax2.set_ylim(0, 14); ax2.set_xlabel("time (s)  - one sample per second"); ax2.legend(loc="upper right", fontsize=8, frameon=False)
    ax2.set_title("Heater control: two thresholds (hysteresis) so it doesn't chatter", loc="left", fontsize=11, fontweight="bold")
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "rtd_adc.png"), dpi=130)
    plt.close(fig)
    print("wrote rtd_adc.png")



def load_switch():
    """One of the 50 load switches: GPIO enable, current sense, fault pin. And what happens on a short."""
    from matplotlib.patches import FancyBboxPatch
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14, 5.2), gridspec_kw={"width_ratios": [1.15, 1]})
    ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis("off")

    def box(x, y, w, h, text, fc, fs=9):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=fc, ec="#333", lw=1.3))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)

    def arrow(x0, y0, x1, y1, label="", c="#333", dy=0.15):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", color=c, lw=1.6))
        if label:
            ax.text((x0 + x1) / 2, (y0 + y1) / 2 + dy, label, ha="center", fontsize=8, color=c)

    box(0.1, 1.0, 2.0, 4.0, "MCU\n\npower manager\ntask\n(single owner)", "#d5e8d4")
    box(4.8, 2.2, 2.2, 1.8, "load switch / eFuse\n(hardware current\nlimit, trips in us)", "#eaf1fb")
    box(8.0, 2.4, 1.9, 1.4, "load\n(heater, radio,\nreaction wheel...)", "#fdf2e3")
    box(4.8, 5.0, 2.2, 0.7, "battery bus (BMS)", "#f2f2f2")
    arrow(5.9, 5.0, 5.9, 4.0, "", "#555")
    arrow(7.0, 3.1, 8.0, 3.1, "power", "#555")
    arrow(2.1, 3.7, 4.8, 3.7, "EN (GPIO out)", MCU)
    arrow(4.8, 2.9, 2.1, 2.9, "I_sense (analog -> ADC)", IMU)
    arrow(4.8, 2.4, 2.1, 2.0, "FAULT (GPIO in, IRQ)", "#c0392b", dy=-0.35)
    ax.text(3.45, 4.35, "pull-down: load OFF\nwhile MCU is in reset", fontsize=7.5, ha="center", color=NOBODY)
    ax.text(5.0, 0.6, "x 50. 50 EN + 50 FAULT pins is a lot: often GPIO expanders\n(I2C/SPI) and muxed or digital (I2C) current monitors.",
            ha="center", fontsize=8.5)
    ax.set_title("One load-switch channel", loc="left", fontsize=11, fontweight="bold")

    # right: short-circuit timeline (log time)
    ev = [(1e-6, "short circuit\nin the load", "#555"),
          (1e-5, "eFuse limits / trips\n(hardware, ~10 us)", MCU),
          (2e-5, "FAULT pin -> IRQ\nISR gives semaphore", "#c0392b"),
          (1e-3, "power manager task:\nmark load FAULTED,\nEN low, telemetry", "#27ae60"),
          (1.0, "retry later? max N times,\nthen latch OFF until\nground says otherwise", NOBODY)]
    for i, (t, txt, c) in enumerate(ev):
        y = 4.5 - i * 1.0
        ax2.plot([t], [y], "o", color=c, ms=9)
        ax2.text(t * 1.6, y, txt, va="center", fontsize=8.5, color=c)
    ax2.set_xscale("log"); ax2.set_xlim(5e-7, 1e3); ax2.set_ylim(0, 5.2)
    ax2.set_yticks([]); ax2.set_xlabel("time after the short (s, log scale)")
    ax2.axvspan(5e-7, 2e-5, color=MCU, alpha=0.07); ax2.text(1e-6, 5.0, "hardware protects", fontsize=9, color=MCU)
    ax2.axvspan(2e-5, 1e3, color="#27ae60", alpha=0.05); ax2.text(5e-4, 5.0, "software decides", fontsize=9, color="#27ae60")
    ax2.set_title("A short circuit: hardware protects in us, software decides in ms", loc="left", fontsize=11, fontweight="bold")
    for sp in ("top", "right", "left"):
        ax2.spines[sp].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "load_switch.png"), dpi=130)
    plt.close(fig)
    print("wrote load_switch.png")



def ethernet_path():
    """Ethernet on an MCU: PHY -> MAC (+ its own DMA) -> lwIP -> command / telemetry tasks."""
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(14, 5.4))
    ax.set_xlim(0, 14); ax.set_ylim(0, 6.4); ax.axis("off")

    def box(x, y, w, h, text, fc, fs=9):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=fc, ec="#333", lw=1.3))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)

    def arrow(x0, y0, x1, y1, label="", c="#333", dy=0.18):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="<->" if label.startswith("<") else "->", color=c, lw=1.6))
        if label:
            ax.text((x0 + x1) / 2, (y0 + y1) / 2 + dy, label.lstrip("<"), ha="center", fontsize=8, color=c)

    box(0.1, 2.3, 1.9, 1.6, "flight computer\n(Linux, Cortex-A)", "white")
    ax.add_patch(FancyBboxPatch((3.0, 0.4), 10.8, 5.3, boxstyle="round,pad=0.05", fc="#f7f7f7", ec="#999", lw=1, ls="--"))
    ax.text(3.2, 5.45, "our MCU board", fontsize=10, color="#666")
    box(3.3, 2.3, 1.5, 1.6, "PHY chip\n(analog\nline driver)", "#eaf1fb")
    arrow(2.0, 3.1, 3.3, 3.1, "<cable", "#555")
    box(5.6, 2.3, 1.9, 1.6, "MAC\n(inside MCU)\n+ its own DMA\n-> RX/TX rings", "#e8f6e8")
    arrow(4.8, 3.1, 5.6, 3.1, "<RMII", MCU)
    box(8.2, 2.3, 1.9, 1.6, "IP stack task\n(lwIP)\nUDP sockets", "#d5e8d4")
    arrow(7.5, 3.1, 8.2, 3.1, "", "#333")
    ax.text(7.85, 3.9, "RX IRQ ->\nsemaphore", ha="center", fontsize=7.5, color="#c0392b")
    box(11.0, 3.6, 2.6, 1.2, "command task\nport 5000: parse, check\nCRC + seq, validate, act", "#fdf2e3", 8.5)
    box(11.0, 1.2, 2.6, 1.2, "telemetry task\nport 5001: pack status\nat 1-10 Hz, send", "#fdf2e3", 8.5)
    arrow(10.1, 3.4, 11.0, 4.2, "", "#333")
    arrow(11.0, 1.8, 10.1, 2.8, "", "#333")
    ax.text(7.0, 0.85, "Push bus: frames arrive whenever the flight computer sends -> the MAC's built-in DMA puts them in RAM rings for you.",
            ha="center", fontsize=9)
    ax.text(7.0, 6.1, "Ethernet on an MCU: you rarely touch bits; you configure MAC + PHY and talk UDP through a small IP stack",
            ha="center", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "ethernet_path.png"), dpi=130)
    plt.close(fig)
    print("wrote ethernet_path.png")



def can_arbitration():
    """Two CAN nodes start sending at the same time. 0 (dominant) beats 1 (recessive); lower ID wins, no data lost."""
    ida, idb = 0x123, 0x125          # 11-bit IDs
    a, b = bits_of(ida, 11), bits_of(idb, 11)
    lose = next(i for i in range(11) if a[i] != b[i])
    fig, ax = plt.subplots(figsize=(13, 4.4))
    rows = [("BMS node\nID 0x123", a, MCU, 2.0, None), ("radio node\nID 0x125", b, IMU, 1.0, lose), ("bus\n(wired-AND)", None, "#333", 0.0, None)]
    for name, bits, c, y, stop in rows:
        if bits is None:
            bits = [a[i] & (b[i] if i <= lose else 1) for i in range(11)]
        xs, ys = [], []
        for i, bit in enumerate(bits):
            if stop is not None and i > stop:
                break
            xs += [i, i + 1]; ys += [y + 0.6 * bit, y + 0.6 * bit]
        ax.plot(xs, ys, color=c, lw=2.2)
        for i, bit in enumerate(bits):
            if stop is not None and i > stop:
                ax.text(i + 0.5, y + 0.3, "-", ha="center", color=NOBODY)
                continue
            ax.text(i + 0.5, y + 0.75, str(bit), ha="center", fontsize=9, color=c)
        ax.text(-0.3, y + 0.3, name, ha="right", va="center", fontsize=9)
    ax.axvspan(lose, lose + 1, color="#c0392b", alpha=0.12)
    ax.annotate("radio sends 1, reads 0 on the bus\n-> it lost: stops, becomes a listener, retries later",
                xy=(lose + 0.5, 1.3), xytext=(lose + 1.6, 1.95), fontsize=9, color="#c0392b",
                arrowprops=dict(arrowstyle="->", color="#c0392b"))
    ax.text(5.5, 3.05, "CAN arbitration: 0 = dominant (wins), 1 = recessive. Lower ID = higher priority. The winner's frame is not damaged.",
            ha="center", fontsize=10.5, fontweight="bold")
    ax.set_xlim(-2.2, 11.3); ax.set_ylim(-0.3, 3.3); ax.axis("off")
    ax.text(5.5, -0.25, "11 ID bits, MSB first", ha="center", fontsize=9, color="#555")
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "can_arbitration.png"), dpi=130)
    plt.close(fig)
    print("wrote can_arbitration.png")



def watchdog_timeline():
    """Watchdog: restarted only when every task reported in. Top: healthy. Middle: a task freezes -> reboot. Bottom: ISR restarts it -> frozen system never reboots."""
    fig, axes = plt.subplots(3, 1, figsize=(13, 7.2), sharex=True)
    T = 6.0
    cases = [("A) Healthy: every task reports in, health task restarts the countdown each second", None, False),
             ("B) Thermal task freezes at t = 2.3 s: no report -> no restart -> countdown hits 0 -> REBOOT", 2.3, False),
             ("C) WRONG design: a timer interrupt restarts it. Thermal task frozen, but the chip never reboots", 2.3, True)]
    for ax, (title, freeze, isr) in zip(axes, cases):
        tasks = ["IMU task", "Thermal task", "Power manager"]
        for i, name in enumerate(tasks):
            y = 3 - i
            ax.text(-0.1, y, name, ha="right", va="center", fontsize=9)
            for k in range(int(T)):
                t = k + 0.35 + 0.1 * i
                dead = freeze is not None and name == "Thermal task" and t > freeze
                ax.plot([t], [y], "s" if not dead else "x", color="#27ae60" if not dead else "#c0392b", ms=8)
            if freeze is not None and name == "Thermal task":
                ax.text(freeze + 0.05, y + 0.35, "frozen", color="#c0392b", fontsize=8)
        # countdown: 1.5 s timeout, restarted at k+0.8 if all reported (or always, if isr)
        xs, ys, level, t, rebooted = [0.0], [1.5], 1.5, 0.0, None
        for k in range(int(T)):
            restart_t = k + 0.8
            ok = isr or freeze is None or restart_t < freeze
            # decay until restart_t
            if rebooted is None:
                end = restart_t if ok else restart_t
                xs.append(end); ys.append(level - (end - t)); level -= (end - t); t = end
                if level <= 0:
                    rebooted = t + level; break
                if ok:
                    xs.append(t); ys.append(1.5); level = 1.5
        if rebooted is None and level - (T - t) <= 0 and not isr and freeze is not None:
            rebooted = t + level
        if rebooted is not None:
            xs[-1] = rebooted; ys[-1] = 0
        else:
            xs.append(T); ys.append(level - (T - t))
        ys = [y / 1.5 * 0.9 - 0.1 for y in ys]
        ax.plot(xs, ys, color=MCU, lw=2)
        ax.text(-0.1, 0.35, "watchdog\ncountdown", ha="right", va="center", fontsize=9, color=MCU)
        ax.axhline(-0.1, color="#999", lw=0.8, ls=":")
        ax.text(6.02, 0.8, "1.5 s left", fontsize=8, color=MCU, va="center")
        ax.text(6.02, -0.1, "0 s left = REBOOT", fontsize=8, color="#c0392b", va="center")
        ax.axhline(0.8, color=MCU, lw=0.6, ls=":", alpha=0.6)
        if rebooted is not None:
            ax.axvline(rebooted, color="#c0392b", lw=2)
            ax.text(rebooted + 0.05, 1.0, "countdown = 0\nchip REBOOTS,\nthen reports why", color="#c0392b", fontsize=9, va="center")
        if isr:
            ax.text(4.2, 1.15, "restarted anyway by the ISR:\nfrozen task never detected", color="#c0392b", fontsize=9)
        ax.set_title(title, loc="left", fontsize=10.5, fontweight="bold")
        ax.set_ylim(-0.4, 3.5); ax.set_yticks([])
        for sp in ("top", "right", "left"):
            ax.spines[sp].set_visible(False)
    axes[-1].set_xlabel("time (s)   green square = task reports \"I'm alive\"; the countdown restarts only after all three reported")
    axes[-1].set_xlim(-0.05, T + 0.9)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "watchdog_timeline.png"), dpi=130)
    plt.close(fig)
    print("wrote watchdog_timeline.png")


if __name__ == "__main__":
    i2c_zoom()
    i2c_full()
    i2c_dead()
    spi_full()
    spi_modes()
    uart_rs422()
    uart_clock_drift()
    uart_interrupt_timeline()
    dma_vs_irq()
    dma_channels()
    imu_spi_duty()
    rtd_adc()
    load_switch()
    ethernet_path()
    can_arbitration()
    watchdog_timeline()
