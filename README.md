![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Protocol Emulator ASIC

A chip that can be reprogrammed after it is made to speak wired protocols (UART, SPI, I2C, ...). A CPU running 4 programs decides *what* to send or receive. 8 timed ports decide *when*, to the exact clock.

Tiny Tapeout, IHP 130 nm CMOS5L, 8x4 tiles, 50 MHz.

## Status

<table>
  <tbody>
    <tr><td><strong>Works in simulation</strong></td><td>CPU with its SRAM, 8 timed ports, pin layer, assembler, 5 example programs</td></tr>
    <tr><td><strong>Not built yet</strong></td><td>FIFOs, final host SPI link + IRQ, logic cells, debug</td></tr>
  </tbody>
</table>

## Where things are

<table>
  <tbody>
    <tr><td><a href="docs/info.md">docs/info.md</a></td><td>Datasheet page</td></tr>
    <tr><td><a href="docs/architecture.md">docs/architecture.md</a></td><td>Every block and how it behaves</td></tr>
    <tr><td><a href="docs/isa.md">docs/isa.md</a></td><td>The 16 instruction types</td></tr>
    <tr><td><a href="docs/host_interface.md">docs/host_interface.md</a></td><td>How a host loads and starts programs</td></tr>
    <tr><td><a href="docs/verification.md">docs/verification.md</a></td><td>What every test checks</td></tr>
    <tr><td><a href="src">src</a></td><td>Verilog. <code>project.v</code> connects everything</td></tr>
    <tr><td><a href="tools">tools</a></td><td>Assembler</td></tr>
    <tr><td><a href="firmware">firmware</a></td><td>Example programs</td></tr>
    <tr><td><a href="test">test</a></td><td>Tests (cocotb + Icarus)</td></tr>
  </tbody>
</table>

## Try it

```sh
pip install -r test/requirements.txt
python tools/asm.py firmware/uart_tx.asm
cd test && make -B
```

## Credits

- SRAM hookup: [Tiny Tapeout's SRAM example](https://github.com/TinyTapeout/ttihp-cmos5l-sram-example)
- SRAM power files (`odb_stripes.py`, `librelane_plugin_sram_pdn.py`): based on [Ken Pettit's PRISM](https://github.com/kdp1965/ihp-um-janestreet-prism), Apache-2.0
