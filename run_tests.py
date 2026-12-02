"""run_tests.py - a minimal test framework + tests for the simulated SoC.

The tests only use the Device API, so pointing them at real hardware means
swapping SimTransport for SerialTransport. That is the "test re-use across
platforms" idea (model -> FPGA -> silicon).
"""
import sys
from regtool import Device, SimTransport, RegError, RAM_BASE

TESTS = []


def test(fn):                      # decorator: registers a test
    TESTS.append(fn)
    return fn


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def expect_error(fn, *args):
    try:
        fn(*args)
    except RegError:
        return
    raise AssertionError("expected RegError, got success")


@test
def chip_id(dev):
    expect(dev.read32("ID") == 0xC0DE0001, "wrong chip ID")


@test
def id_is_read_only(dev):
    expect_error(dev.write32, "ID", 0x1234)


@test
def ram_readback(dev):
    data = [0xDEADBEEF, 0x01234567, 0xCAFEBABE, 0x0]
    dev.write_block(RAM_BASE, data)
    expect(dev.read_block(RAM_BASE, 4) == data, "RAM readback mismatch")


@test
def unaligned_access_rejected(dev):
    expect_error(dev.read32, RAM_BASE + 2)


@test
def bad_address_rejected(dev):
    expect_error(dev.read32, 0x50000000)


@test
def dma_copy(dev):
    src, dst = RAM_BASE, RAM_BASE + 0x100
    data = [0x11111111, 0x22222222, 0x33333333, 0x44444444]
    dev.write_block(src, data)
    dev.write32("DMA_SRC", src)
    dev.write32("DMA_DST", dst)
    dev.write32("DMA_LEN", 16)
    dev.write_field("DMA_CTRL.START", 1)
    expect(dev.read_field("DMA_STATUS.DONE") == 1, "DMA never signalled DONE")
    expect(dev.read_block(dst, 4) == data, "DMA data mismatch")


@test
def dma_out_of_range_sets_error(dev):
    dev.write32("DMA_SRC", RAM_BASE)
    dev.write32("DMA_DST", RAM_BASE + 0xFF8)
    dev.write32("DMA_LEN", 64)                    # runs past end of RAM
    dev.write_field("DMA_CTRL.START", 1)
    expect(dev.read_field("DMA_STATUS.ERROR") == 1, "ERROR flag not set")


@test
def interrupt_masking(dev):
    dev.write32("DMA_SRC", RAM_BASE); dev.write32("DMA_DST", RAM_BASE + 0x80)
    dev.write32("DMA_LEN", 4)
    dev.write_field("DMA_CTRL.START", 1)
    expect(dev.read_field("INTC_PENDING.DMA_DONE") == 1, "pending not set")
    expect(dev.read_field("INTC_IRQ_OUT.DMA_DONE") == 0, "IRQ fired while masked")
    dev.write_field("INTC_ENABLE.DMA_DONE", 1)
    expect(dev.read_field("INTC_IRQ_OUT.DMA_DONE") == 1, "IRQ not raised when enabled")


@test
def interrupt_write_one_to_clear(dev):
    dev.write32("DMA_SRC", RAM_BASE); dev.write32("DMA_DST", RAM_BASE + 0x80)
    dev.write32("DMA_LEN", 4)
    dev.write_field("DMA_CTRL.START", 1)
    dev.write32("INTC_PENDING", 0x1)              # W1C: writing 1 clears
    expect(dev.read32("INTC_PENDING") == 0, "pending bit not cleared")


def main():
    t = SimTransport("./target_sim")
    dev = Device(t)
    passed = 0
    for fn in TESTS:
        dev.reset()                               # every test starts clean
        try:
            fn(dev)
            print(f"PASS  {fn.__name__}")
            passed += 1
        except Exception as e:
            print(f"FAIL  {fn.__name__}: {e}")
    t.close()
    print(f"\n{passed}/{len(TESTS)} passed")
    sys.exit(0 if passed == len(TESTS) else 1)


if __name__ == "__main__":
    main()
