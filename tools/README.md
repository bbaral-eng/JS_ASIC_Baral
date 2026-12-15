# Tools

`asm.py` turns a program (text) into the 16-bit words that go into the SRAM. `isa.py` holds the bits of every instruction.

```sh
python tools/asm.py firmware/uart_tx.asm                    # show every word next to its line
python tools/asm.py firmware/uart_tx.asm --at 128 -o x.hex  # place it at slot 128, write a .hex file
python tools/asm.py --dis x.hex                             # words back to text
```

## Writing a program

```
; text after ; is ignored
BIT = 434                              ; a name for a number, + - * / allowed
.port p0 mode=shift_out out=8 idle=1   ; what the host must set up

        SET  r1, BIT
        PSET p0, period, r1
loop:   PULL r1                        ; loop = the slot of this instruction
        JMP  loop
```

All 16 instruction types are in [docs/isa.md](../docs/isa.md). Written like this:

<table>
  <tbody>
    <tr><td><strong>Math</strong></td><td><code>ADD SUB AND OR XOR MOV rd, rs</code> &middot; <code>SHL SHR rd, 0..15</code> &middot; <code>ADDI rd, -512..511</code></td></tr>
    <tr><td><strong>Flags only</strong></td><td><code>CMP rd, rs</code> (SUB) &middot; <code>TST rd, rs</code> (AND) &middot; <code>.NW</code> after any math name, like <code>ADD.NW</code></td></tr>
    <tr><td><strong>Constants</strong></td><td><code>LDI</code> low byte, <code>LUI</code> high byte &middot; <code>SET rd, 0..65535</code> writes <code>LDI</code>, plus <code>LUI</code> if over 255</td></tr>
    <tr><td><strong>Jumps</strong></td><td><code>JMP label</code> &middot; <code>BR Z, label</code> (also <code>!Z C !C N !N</code>) &middot; <code>DJNZ rd, label</code></td></tr>
    <tr><td><strong>Time</strong></td><td><code>NOW rd</code> &middot; <code>WAIT time, rs</code> &middot; both take a scale 0&ndash;7 at the end</td></tr>
    <tr><td><strong>Waiting</strong></td><td><code>WAIT high, pin</code> &middot; <code>WAIT low, pin</code> &middot; <code>WAIT set, flag</code> &middot; <code>WAIT clear, flag</code> &middot; <code>WAIT tx_data</code> &middot; <code>WAIT rx_data</code> &middot; <code>WAIT rx_room</code></td></tr>
    <tr><td><strong>FIFOs</strong></td><td><code>PULL rd</code> &middot; <code>PULL rd, other</code> &middot; <code>PUSH rs</code> &middot; <code>PUSH rs, program</code></td></tr>
    <tr><td><strong>Ports</strong></td><td><code>PSET p0, data, rs</code> (also <code>period count control</code>) &middot; <code>PARM p0, rs</code> &middot; <code>PGET rd, p0, status</code> (also <code>time data</code>)</td></tr>
    <tr><td><strong>Other</strong></td><td><code>FLAG set, 0</code> &middot; <code>FLAG clear, 0</code> &middot; <code>NOP</code> &middot; <code>HALT</code> &middot; <code>.word 0x1234</code></td></tr>
  </tbody>
</table>

## `.port`

Adds no words. It says what the host must set before the program runs. Anything left out is 0.

<table>
  <tbody>
    <tr><td><code>mode</code></td><td><code>drive</code> <code>shift_out</code> <code>shift_in</code> <code>capture</code></td></tr>
    <tr><td><code>out</code> / <code>in</code></td><td>First out pin 0&ndash;13 / first in pin 0&ndash;12. Without <code>out</code> the port drives nothing</td></tr>
    <tr><td><code>pins</code></td><td>1, 2, 4 or 8 pins at once</td></tr>
    <tr><td><code>msb</code></td><td>1 = highest bit first</td></tr>
    <tr><td><code>idle</code></td><td>Pin level before the first job</td></tr>
    <tr><td><code>open_drain</code></td><td>1 = only pulls to 0 (pins 0&ndash;7)</td></tr>
    <tr><td><code>edge</code> / <code>clock</code></td><td><code>time</code>, or <code>rise</code> <code>fall</code> <code>any</code> of the in pin <code>clock</code></td></tr>
    <tr><td><code>scale</code></td><td>Time unit = 2<sup>scale</sup> clocks</td></tr>
  </tbody>
</table>

Mistakes are reported all at once, with the file, the line and the allowed range.
