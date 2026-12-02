"""regtool.py - host-side register access library.

Layers (bottom to top):
  Transport  : moves text commands to a target (simulator now, UART/JTAG later)
  Device     : read/write 32-bit registers by address or by NAME.FIELD
  REGMAP     : the register definitions, kept as data, separate from code
"""
import subprocess


class RegError(Exception):
    pass


# ---- 1. Transport layer: the only part that changes between platforms ----
class Transport:
    def xfer(self, line: str) -> str:
        raise NotImplementedError


class SimTransport(Transport):
    """Talks to the C++ simulator over pipes (stands in for a UART)."""
    def __init__(self, binary="./target_sim"):
        self.p = subprocess.Popen([binary], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)

    def xfer(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        return self.p.stdout.readline().strip()

    def close(self):
        self.p.stdin.close()
        self.p.wait()


class SerialTransport(Transport):
    """Same protocol over a real serial port (needs `pip install pyserial`)."""
    def __init__(self, port, baud=115200):
        import serial  # imported lazily so the sim works without pyserial
        self.s = serial.Serial(port, baud, timeout=1)

    def xfer(self, line):
        self.s.write((line + "\n").encode())
        return self.s.readline().decode().strip()


# ---- 2. Register map as data: name -> address, fields as (lsb, width) ----
REGMAP = {
    "ID":           {"addr": 0x4000F000, "fields": {}},
    "DMA_SRC":      {"addr": 0x40000000, "fields": {}},
    "DMA_DST":      {"addr": 0x40000004, "fields": {}},
    "DMA_LEN":      {"addr": 0x40000008, "fields": {}},
    "DMA_CTRL":     {"addr": 0x4000000C, "fields": {"START": (0, 1)}},
    "DMA_STATUS":   {"addr": 0x40000010, "fields": {"BUSY": (0, 1), "DONE": (1, 1), "ERROR": (2, 1)}},
    "INTC_ENABLE":  {"addr": 0x40001000, "fields": {"DMA_DONE": (0, 1), "DMA_ERR": (1, 1)}},
    "INTC_PENDING": {"addr": 0x40001004, "fields": {"DMA_DONE": (0, 1), "DMA_ERR": (1, 1)}},
    "INTC_IRQ_OUT": {"addr": 0x40001008, "fields": {"DMA_DONE": (0, 1), "DMA_ERR": (1, 1)}},
}
RAM_BASE = 0x20000000


# ---- 3. Device: the API that tests use ----
class Device:
    def __init__(self, transport: Transport, regmap=REGMAP):
        self.t, self.regmap = transport, regmap

    def _resolve(self, name_or_addr):
        if isinstance(name_or_addr, int):
            return name_or_addr
        return self.regmap[name_or_addr]["addr"]

    def read32(self, target):
        resp = self.t.xfer(f"R {self._resolve(target):x}")
        if not resp.startswith("OK"):
            raise RegError(resp)
        return int(resp.split()[1], 16)

    def write32(self, target, value):
        resp = self.t.xfer(f"W {self._resolve(target):x} {value & 0xFFFFFFFF:x}")
        if resp != "OK":
            raise RegError(resp)

    def reset(self):
        self.t.xfer("RESET")

    def read_field(self, path):                      # e.g. "DMA_STATUS.DONE"
        reg, field = path.split(".")
        lsb, width = self.regmap[reg]["fields"][field]
        return (self.read32(reg) >> lsb) & ((1 << width) - 1)

    def write_field(self, path, value):              # read-modify-write
        reg, field = path.split(".")
        lsb, width = self.regmap[reg]["fields"][field]
        mask = ((1 << width) - 1) << lsb
        self.write32(reg, (self.read32(reg) & ~mask) | ((value << lsb) & mask))

    def write_block(self, addr, words):
        for i, w in enumerate(words):
            self.write32(addr + 4 * i, w)

    def read_block(self, addr, n):
        return [self.read32(addr + 4 * i) for i in range(n)]
