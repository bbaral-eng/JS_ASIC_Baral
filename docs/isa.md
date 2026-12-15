# Instruction Set

Every instruction is 16 bits; bits <code>[15:12]</code> are the opcode. <code>rd</code>/<code>rs</code> = 2 bits (r0&ndash;r3), <code>p</code> = 3 bits (port 0&ndash;7), <code>addr9</code> = 9 bits (0&ndash;511). Unused bits must be 0; anything else sets the bad-instruction flag.

<table>
  <thead>
    <tr>
      <th align="left">Op</th>
      <th align="left">Name</th>
      <th align="left">Bits [11:0]</th>
      <th align="left">Meaning</th>
    </tr>
  </thead>
  <tbody>
    <tr><td><code>0</code></td><td><code>SYS</code></td><td><code>[3:0]</code> sub</td><td>0 = <code>NOP</code> (so <code>0x0000</code> is harmless), 1 = <code>HALT</code></td></tr>
    <tr><td><code>1</code></td><td><code>ALU</code></td><td><code>[11:10]</code> rd, <code>[9:8]</code> rs, <code>[7:5]</code> fn, <code>[4]</code> nw, <code>[3:0]</code> sh</td><td>fn: ADD SUB AND OR XOR MOV SHL SHR. SHL/SHR shift <code>rd</code> by sh (rs unused). nw = 1: set flags only, don't write (<code>CMP</code>, <code>TST</code>)</td></tr>
    <tr><td><code>2</code></td><td><code>LDI</code></td><td><code>[11:10]</code> rd, <code>[7:0]</code> imm8</td><td><code>rd = imm8</code> (top byte 0)</td></tr>
    <tr><td><code>3</code></td><td><code>LUI</code></td><td><code>[11:10]</code> rd, <code>[7:0]</code> imm8</td><td><code>rd[15:8] = imm8</code>, low byte kept</td></tr>
    <tr><td><code>4</code></td><td><code>ADDI</code></td><td><code>[11:10]</code> rd, <code>[9:0]</code> imm10</td><td><code>rd += imm10</code>, signed &minus;512&hellip;511</td></tr>
    <tr><td><code>5</code></td><td><code>JMP</code></td><td><code>[8:0]</code> addr9</td><td><code>PC = addr9</code></td></tr>
    <tr><td><code>6</code></td><td><code>BR</code></td><td><code>[11:9]</code> cond, <code>[8:0]</code> addr9</td><td>cond: 0 Z, 1 !Z, 2 C, 3 !C, 4 N, 5 !N (6&ndash;7 reserved)</td></tr>
    <tr><td><code>7</code></td><td><code>DJNZ</code></td><td><code>[11:10]</code> rd, <code>[8:0]</code> addr9</td><td><code>rd -= 1</code>; jump if <code>rd &ne; 0</code>. Flags unchanged.</td></tr>
    <tr><td><code>8</code></td><td><code>NOW</code></td><td><code>[11:10]</code> rd, <code>[6:4]</code> scale</td><td><code>rd = now[scale+15:scale]</code></td></tr>
    <tr><td><code>9</code></td><td><code>WAIT</code></td><td><code>[11:9]</code> kind, <code>[8:4]</code> arg</td><td>kind: 0 time (arg[4:3] = rd, arg[2:0] = scale, until <code>now[scale+15:scale] &minus; rd &ge; 0</code> signed), 1 pin high, 2 pin low (arg = pin 0&ndash;18), 3 TX FIFO has data, 4 RX FIFO has room, 5 flag set, 6 flag clear (arg[4:3] = flag), 7 own RX FIFO has data. No port waits: poll with <code>PGET</code> (avoids [5])</td></tr>
    <tr><td><code>A</code></td><td><code>PULL</code></td><td><code>[11:10]</code> rd, <code>[9]</code> other</td><td>TX FIFO &rarr; <code>rd</code>, or own RX FIFO (numbers from other contexts) if other = 1; blocks if empty</td></tr>
    <tr><td><code>B</code></td><td><code>PUSH</code></td><td><code>[11:10]</code> rs, <code>[9]</code> other, <code>[8:7]</code> ctx</td><td><code>rs</code> &rarr; own RX FIFO, or context <code>ctx</code>'s if other = 1; blocks if full</td></tr>
    <tr><td><code>C</code></td><td><code>PSET</code></td><td><code>[11:9]</code> p, <code>[8:7]</code> field, <code>[6:5]</code> rs</td><td>field: 0 data, 1 period, 2 bit count, 3 control (rs bit 0 = cancel jobs, bit 1 = clear <code>late</code> + <code>overrun</code>)</td></tr>
    <tr><td><code>D</code></td><td><code>PARM</code></td><td><code>[11:9]</code> p, <code>[8:7]</code> rs</td><td>Arm port p at time <code>rs</code>. The hold entry snapshots T + data + bit count, so the next <code>PSET</code> can't disturb an armed action. Period is a port setting (change only when idle). Hold full &rarr; blocks.</td></tr>
    <tr><td><code>E</code></td><td><code>PGET</code></td><td><code>[11:9]</code> p, <code>[8:7]</code> field, <code>[6:5]</code> rd</td><td>field: 0 status (bit 0 busy, 1 hold full, 2 data ready, 3 LATE, 4 OVERRUN), 1 captured time, 2 received data. Sets <code>Z</code>, <code>N</code>.</td></tr>
    <tr><td><code>F</code></td><td><code>FLAG</code></td><td><code>[11:10]</code> op, <code>[9:8]</code> f</td><td>op: 0 clear, 1 set (2&ndash;3 reserved)</td></tr>
  </tbody>
</table>

Flags (per context):
<ul>
  <li><code>Z</code>: result was 0. Set by <code>ALU</code>, <code>ADDI</code>, <code>PGET</code>.</li>
  <li><code>N</code>: result bit 15. Set by <code>ALU</code>, <code>ADDI</code>, <code>PGET</code>. <code>SUB r2, r0</code> with <code>r2 = now</code> then <code>BR N</code> = &ldquo;is T still ahead?&rdquo; (wrap-safe).</li>
  <li><code>C</code>: ADD carry out; SUB borrow; SHL/SHR last bit shifted out. Set by <code>ALU</code>, <code>ADDI</code>. <code>SHR rd, 1</code> puts the next LSB-first bit in <code>C</code> (UART, CRC).</li>
  <li><code>LDI</code>, <code>LUI</code>, <code>DJNZ</code>, <code>NOW</code>, moves to/from FIFOs and ports: flags unchanged (except <code>PGET</code>).</li>
</ul>

Example: <code>ADDI r0, 434</code> (next UART bit time at 115200 baud) = <code>0100 00 0110110010</code> = <code>0x41B2</code>.

Port bit rules (host sets per port at load: pin, mode, bit order, idle level, open-drain):
<ul>
  <li><code>SHIFT_OUT</code>: LSB-first built (see <code>architecture.md</code>). MSB-first sends bit 15 and shifts left (so left-justify an n-bit value). Pin keeps the last bit when done.</li>
  <li><code>SHIFT_IN</code>: LSB-first built (see <code>architecture.md</code>). MSB-first enters at bit 0 and shifts left (right-justified).</li>
  <li><code>DRIVE</code> uses data bit 0. Open-drain: 1 = release, 0 = pull low.</li>
  <li>Several ports may read one pin; only one drives it (I2C: a <code>DRIVE</code> port and a <code>SAMPLE</code> port on SDA).</li>
</ul>
