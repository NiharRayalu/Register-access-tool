# regtool - register access and test framework for a simulated SoC

A small pre-silicon style setup: a C++ simulated SoC target, a Python host library
to access its registers by name/field, and a test framework that runs against it.

## Layout
- `target_sim.cpp` - simulated SoC: 4 KB RAM, DMA engine, interrupt controller, chip ID.
  Speaks a UART-like text protocol (`R addr`, `W addr val`, `RESET`).
- `regtool.py` - Transport (sim / serial), register map as data, Device API.
- `run_tests.py` - decorator-based test framework + 9 tests.

## Run
    make test

## Design points
- Tests use only the `Device` API. Swap `SimTransport` for `SerialTransport` to
  target an FPGA/board that implements the same protocol (test re-use across platforms).
- The register map is data, so adding a peripheral does not change the library code.
- Models real register behaviour: read-only regs, write-1-to-clear, self-clearing
  start bit, interrupt pending vs. enable masking, alignment and address errors.

## Ideas to extend
- Add a timer peripheral and a DMA "busy" period so tests must poll with a timeout.
- Load the register map from a JSON/YAML file.
- Add a boot-ROM model (boot-device select register, ROM->RAM copy, jump flag).
