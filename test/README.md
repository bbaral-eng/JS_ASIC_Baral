# Tests

[cocotb](https://docs.cocotb.org/en/stable/) + Icarus Verilog. What each test checks: [docs/verification.md](../docs/verification.md).

```sh
pip install -r requirements.txt
make -B                                                     # whole chip
make -B COCOTB_TEST_MODULES=test_firmware                   # the programs in firmware/
make -B TOPLEVEL=cpu COCOTB_TEST_MODULES=test_cpu           # one block: also timed_port, pin_ctrl, alu, regfile, decoder, program_sram
make -B TOPLEVEL=tb_pc COCOTB_TEST_MODULES=test_pc          # program counter
python -m pytest test_asm.py                                # assembler, no simulator
```

`make` says success even if a test fails. Look for `FAIL=0`.

GitHub also runs the whole-chip tests on the finished chip's gates (`make -B GATES=yes`).

Waveforms of the last whole-chip run: `gtkwave tb.fst tb.gtkw`
