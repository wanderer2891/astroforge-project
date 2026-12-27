"""
I2C and SPI timing diagrams for an IMU read (address 0x68, register 0x3B).

Run:  python protocol_timing.py        (needs matplotlib:  pip install matplotlib)
Writes PNGs next to this script:
  i2c_1_zoom_start_address_ack.png   START + address byte + W bit + ACK, close up
  i2c_2_full_read.png                full 2-byte read: S, 0x68+W, A, 0x3B, A, Sr, 0x68+R, A, D0, A, D1, N, P
  i2c_3_dead_imu_nack.png            nobody ACKs the address -> NACK -> STOP
  spi_1_full_read.png                same read over SPI (mode 0)
  spi_2_modes.png                    the 4 SPI modes (CPOL, CPHA) side by side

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


if __name__ == "__main__":
    i2c_zoom()
    i2c_full()
    i2c_dead()
    spi_full()
    spi_modes()
