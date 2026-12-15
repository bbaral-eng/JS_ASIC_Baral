# Host Interface

**Temporary** (`host_stub.v`). The final SPI link with FIFOs and IRQ replaces it, and these frames will change.

<table>
  <tbody>
    <tr><td><strong>Pins</strong></td><td><code>ui[0]</code> CS (low = selected), <code>ui[1]</code> SCK, <code>ui[2]</code> MOSI, <code>uo[0]</code> MISO. <code>uo[1]</code> IRQ: always 0</td></tr>
    <tr><td><strong>Speed</strong></td><td>SCK up to clock &divide; 8 (6.25 MHz)</td></tr>
    <tr><td><strong>Frame</strong></td><td>24 bits, highest bit first: field (5), port or program (3), value (16). MOSI read when SCK rises. Takes effect when CS rises</td></tr>
    <tr><td><strong>Reading</strong></td><td>Send field 7, then any frame (field 31 does nothing). The answer comes out on MISO in its first 16 bits</td></tr>
  </tbody>
</table>

## Fields

<table>
  <thead>
    <tr><th align="left">Field</th><th align="left">Sets</th><th align="left">Value</th></tr>
  </thead>
  <tbody>
    <tr><td>0</td><td>Program's start</td><td><code>[8:0]</code> slot</td></tr>
    <tr><td>1</td><td><code>run</code></td><td><code>[3:0]</code> 1 bit per program, 0 = stopped</td></tr>
    <tr><td>2</td><td>Port owners</td><td>2 bits per port, port 0 at the bottom: the program that may use it</td></tr>
    <tr><td>3</td><td>Port's job</td><td><code>[1:0]</code> mode (0 DRIVE, 1 SHIFT_OUT, 2 SHIFT_IN, 3 CAPTURE), <code>[7]</code> highest bit first</td></tr>
    <tr><td>4</td><td>Port's pins</td><td><code>[3:0]</code> out_start, <code>[7:4]</code> in_start, <code>[11:8]</code> trig_sel, <code>[13:12]</code> width, <code>[14]</code> out_en, <code>[15]</code> open_drain</td></tr>
    <tr><td>5</td><td>Port's setup</td><td><code>[2:0]</code> scale, <code>[4:3]</code> trig_mode, <code>[15:8]</code> idle</td></tr>
    <tr><td>6</td><td>SRAM slot</td><td><code>[8:0]</code> slot that fields 7 and 8 use next</td></tr>
    <tr><td>7</td><td>Read</td><td>0 = port's <code>rx_data</code>, 1 = port's status (busy, full, ready, late, overrun from bit 0), 2 = CPU (<code>[3:0]</code> halted, <code>[7:4]</code> fault, <code>[11:8]</code> flags), 3 = SRAM word, then slot + 1</td></tr>
    <tr><td>8</td><td>SRAM word</td><td>The word, then slot + 1</td></tr>
  </tbody>
</table>

What each port setting does: `architecture.md`.

## Starting a program

<ol>
  <li>For each port: fields 3, 5, then <strong>4 last</strong>. Field 4 connects the port to its pins. If <code>idle</code> is not set by then, a pin that should rest at 1 drops to 0 for a moment, which a UART or I2C device takes as a start</li>
  <li>Owners: field 2</li>
  <li>Program: field 6 (first slot), then field 8 once per word</li>
  <li>Start: field 0</li>
  <li>Go: field 1</li>
</ol>

`Chip.load_asm` in `test/chip.py` does steps 1&ndash;4 from a firmware file.
