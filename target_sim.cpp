// target_sim.cpp - a tiny simulated SoC "target" that speaks a UART-like
// text protocol on stdin/stdout. It stands in for real hardware (FPGA/silicon)
// so the SAME host tool and tests can later be pointed at a real board.
//
// Protocol (one command per line):
//   R <addr>          -> "OK 0x<value>"  or "ERR <reason>"
//   W <addr> <value>  -> "OK"            or "ERR <reason>"
//   RESET             -> "OK"
#include <cstdint>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>

namespace memmap {
constexpr uint32_t RAM_BASE   = 0x20000000, RAM_SIZE = 0x1000;  // 4 KB
constexpr uint32_t DMA_BASE   = 0x40000000;
constexpr uint32_t DMA_SRC    = DMA_BASE + 0x00;
constexpr uint32_t DMA_DST    = DMA_BASE + 0x04;
constexpr uint32_t DMA_LEN    = DMA_BASE + 0x08;
constexpr uint32_t DMA_CTRL   = DMA_BASE + 0x0C;  // bit0 START (self-clearing)
constexpr uint32_t DMA_STATUS = DMA_BASE + 0x10;  // bit0 BUSY, bit1 DONE, bit2 ERROR
constexpr uint32_t INTC_BASE    = 0x40001000;
constexpr uint32_t INTC_ENABLE  = INTC_BASE + 0x00;
constexpr uint32_t INTC_PENDING = INTC_BASE + 0x04;  // write-1-to-clear
constexpr uint32_t INTC_IRQ_OUT = INTC_BASE + 0x08;  // read-only: pending & enable
constexpr uint32_t ID_REG     = 0x4000F000;           // read-only
constexpr uint32_t CHIP_ID    = 0xC0DE0001;
}  // namespace memmap

enum IrqBit : uint32_t { IRQ_DMA_DONE = 1u << 0, IRQ_DMA_ERR = 1u << 1 };

class Soc {
 public:
  Soc() { reset(); }
  void reset() {
    std::memset(ram_, 0, sizeof ram_);
    src_ = dst_ = len_ = status_ = enable_ = pending_ = 0;
  }

  bool read(uint32_t a, uint32_t& v, std::string& err) {
    if (in_ram(a)) { if (!aligned(a, err)) return false; std::memcpy(&v, &ram_[a - memmap::RAM_BASE], 4); return true; }
    switch (a) {
      case memmap::ID_REG:      v = memmap::CHIP_ID; return true;
      case memmap::DMA_SRC:     v = src_;     return true;
      case memmap::DMA_DST:     v = dst_;     return true;
      case memmap::DMA_LEN:     v = len_;     return true;
      case memmap::DMA_CTRL:    v = 0;        return true;
      case memmap::DMA_STATUS:  v = status_;  return true;
      case memmap::INTC_ENABLE: v = enable_;  return true;
      case memmap::INTC_PENDING:v = pending_; return true;
      case memmap::INTC_IRQ_OUT:v = pending_ & enable_; return true;
    }
    err = "bad address"; return false;
  }

  bool write(uint32_t a, uint32_t v, std::string& err) {
    if (in_ram(a)) { if (!aligned(a, err)) return false; std::memcpy(&ram_[a - memmap::RAM_BASE], &v, 4); return true; }
    switch (a) {
      case memmap::DMA_SRC:  src_ = v; return true;
      case memmap::DMA_DST:  dst_ = v; return true;
      case memmap::DMA_LEN:  len_ = v; return true;
      case memmap::DMA_CTRL: if (v & 1u) run_dma(); return true;
      case memmap::DMA_STATUS: status_ &= ~v; return true;       // W1C
      case memmap::INTC_ENABLE: enable_ = v; return true;
      case memmap::INTC_PENDING: pending_ &= ~v; return true;    // W1C
      case memmap::ID_REG: case memmap::INTC_IRQ_OUT:
        err = "read-only register"; return false;
    }
    err = "bad address"; return false;
  }

 private:
  static bool in_ram(uint32_t a) { return a >= memmap::RAM_BASE && a < memmap::RAM_BASE + memmap::RAM_SIZE; }
  static bool aligned(uint32_t a, std::string& e) { if (a & 3u) { e = "unaligned access"; return false; } return true; }

  void run_dma() {
    // Check the whole transfer stays inside RAM; otherwise flag an error.
    bool ok = in_ram(src_) && in_ram(dst_) && len_ > 0 &&
              src_ + len_ <= memmap::RAM_BASE + memmap::RAM_SIZE &&
              dst_ + len_ <= memmap::RAM_BASE + memmap::RAM_SIZE;
    if (!ok) { status_ |= 0x4; pending_ |= IRQ_DMA_ERR; return; }
    std::memmove(&ram_[dst_ - memmap::RAM_BASE], &ram_[src_ - memmap::RAM_BASE], len_);
    status_ |= 0x2;               // DONE
    pending_ |= IRQ_DMA_DONE;     // raise interrupt (visible on IRQ_OUT if enabled)
  }

  uint8_t  ram_[memmap::RAM_SIZE];
  uint32_t src_, dst_, len_, status_, enable_, pending_;
};

int main() {
  Soc soc;
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::string cmd, err;
    in >> cmd;
    if (cmd == "RESET") { soc.reset(); std::cout << "OK\n"; }
    else if (cmd == "R") {
      uint32_t a, v;
      if (in >> std::hex >> a && soc.read(a, v, err))
        std::cout << "OK 0x" << std::hex << std::setw(8) << std::setfill('0') << v << "\n";
      else std::cout << "ERR " << (err.empty() ? "parse error" : err) << "\n";
    } else if (cmd == "W") {
      uint32_t a, v;
      if (in >> std::hex >> a >> v && soc.write(a, v, err)) std::cout << "OK\n";
      else std::cout << "ERR " << (err.empty() ? "parse error" : err) << "\n";
    } else std::cout << "ERR unknown command\n";
    std::cout.flush();
  }
}
