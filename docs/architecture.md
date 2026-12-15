# Architecture

<table>
  <tbody>
    <tr>
      <td><strong>Input sync</strong><br><code>pin_in.v</code></td>
      <td>Every input (<code>ui_in</code>, <code>uio_in</code>) passes through 2 flip-flops &rarr; <code>ui_sync</code>, <code>uio_sync</code>. Guards against metastability; adds a fixed 2-clock delay.</td>
    </tr>
    <tr>
      <td><strong>Time counter</strong><br><code>timer.v</code></td>
      <td><strong>24-bit</strong> <code>now</code>, +1 every clock, 0 at reset. Wraps every 2<sup>24</sup> clocks (0.34 s at 50 MHz). Ports read a 16-bit slice.</td>
    </tr>
    <tr>
      <td><strong>Timed port</strong><br><code>timed_port.v</code></td>
      <td>
        Does one <strong>job</strong> on an exact clock.
        <ul>
          <li><strong>DRIVE</strong> (0): at <code>t</code>, pin = <code>data</code>. Once.</li>
          <li><strong>SHIFT_OUT</strong> (1): from <code>t</code>, sends <code>count</code> bits, one per <code>period</code>. Pin keeps the last bit.</li>
          <li><strong>SHIFT_IN</strong> (2): from <code>t</code>, reads <code>count</code> bits, one per <code>period</code> &rarr; <code>rx_data</code>.</li>
          <li><strong>CAPTURE</strong> (3): from <code>t</code>, first change on <code>pin_level[0]</code> &rarr; its time in <code>rx_data</code>. Waits however long it takes.</li>
        </ul>
        <strong>Job</strong> (copied on a 1-clock <code>arm</code>): <code>t</code>, <code>data</code>, <code>mode</code>, <code>count</code> (1&ndash;16, 0 acts as 1), <code>period</code>, <code>msb_first</code>.
        <br><br>
        <strong>Timing</strong>
        <ul>
          <li>Fires when bit 15 of <code>now &minus; t</code> is 0: wrap-safe. <code>t</code> within 32,767 units of now.</li>
          <li>Pin changes 1 clock after the action, same for every port.</li>
          <li><code>t</code> already passed &rarr; acts next clock, sets <code>late</code>. Overdue bits go out one per clock until caught up.</li>
          <li>SHIFT_IN and CAPTURE use <code>now &minus; 2</code>: times match the real pin, not the synced one.</li>
        </ul>
        <strong>Two slots</strong>: current job + 1 waiting. Waiting moves up on the clock the current one ends; each keeps its own <code>period</code> and bit order. <code>busy</code> = current slot used. <code>full</code> = both used; another <code>arm</code> is ignored. <code>cancel</code> empties both and sets the pins to <code>idle</code>.
        <br><br>
        <strong>Flags</strong>
        <ul>
          <li><code>ready</code>: unread result in <code>rx_data</code>. <code>rx_read</code> clears it.</li>
          <li><code>overrun</code> (sticky): result arrived while the last was unread.</li>
          <li><code>late</code> (sticky, time mode only): first action came after <code>t</code>. Job still runs.</li>
          <li><code>flag_clr</code> clears <code>late</code>, <code>overrun</code>. A new event on the same clock wins.</li>
        </ul>
        <strong>Setup</strong> (fixed per port)
        <ul>
          <li><code>width</code> 0&ndash;3: 1, 2, 4 or 8 neighbouring pins at once (<code>pin_out[7:0]</code>, <code>pin_level[7:0]</code>).</li>
          <li><code>scale</code> 0&ndash;7: time unit = 2<sup>scale</sup> clocks (compares <code>now[scale+15:scale]</code>). 7 reaches 4.2 M clocks (300 baud).</li>
          <li><code>trig_mode</code>: 0 = at <code>t</code>. 1 / 2 / 3 = each rising / falling / any edge of <code>trig_in</code>; <code>t</code>, <code>period</code> ignored; CAPTURE starts at once.</li>
          <li><code>idle</code>: <code>pin_out</code> after reset and <code>cancel</code> (UART TX = 1).</li>
        </ul>
        <strong>Bit order</strong> (<code>msb_first</code>): 0 = sends from the bottom of <code>data</code>, result at the top of <code>rx_data</code>. 1 = sends from the top, result at the bottom.
      </td>
    </tr>
    <tr>
      <td><strong>Pin layer</strong><br><code>pin_ctrl.v</code></td>
      <td>
        <ul>
          <li><strong>Out pins</strong> 0&ndash;13: 0&ndash;7 = <code>uio[7:0]</code>, 8&ndash;13 = <code>uo[7:2]</code></li>
          <li><strong>In pins</strong> 0&ndash;12: 0&ndash;7 = <code>uio[7:0]</code>, 8&ndash;12 = <code>ui[7:3]</code></li>
          <li>Host keeps <code>ui[2:0]</code>, <code>uo[1:0]</code></li>
          <li>Per port: <code>out_start</code>, <code>in_start</code>, <code>trig_sel</code> (4 bits), <code>width</code> (2), <code>out_en</code>, <code>open_drain</code> (1)</li>
          <li>A port drives a run of 1/2/4/8 pins from <code>out_start</code>; past pin 13 is cut off</li>
          <li>A port hears 8 pins from <code>in_start</code> up (<code>pin_level</code>); past pin 12 reads 0</li>
          <li>Two ports on one out pin: highest port wins. Host should never set this</li>
          <li>Any number of ports can read one in pin (I2C: DRIVE + SHIFT_IN on SDA)</li>
          <li>Open-drain on <code>uio</code> only: 0 = enable + low, 1 = let go. <code>uo</code> pins always push</li>
        </ul>
      </td>
    </tr>
    <tr>
      <td><strong>CPU</strong><br><code>cpu/cpu.v</code></td>
      <td>
        <strong>4 programs</strong> take turns, 1 instruction per clock, so each gets 1 every 4 clocks. Each has its own slot number (<code>pc.v</code>), r0&ndash;r3 (<code>regfile.v</code>) and Z N C. They share <code>decoder.v</code>, <code>alu.v</code> and the SRAM. Instructions: <code>isa.md</code>.
        <ul>
          <li><strong>Turns</strong>: <code>ctx</code> counts 0&ndash;3. The SRAM is asked for program <code>ctx + 1</code>'s instruction while <code>ctx</code> runs</li>
          <li><strong><code>run</code></strong> (host, 1 bit per program): 0 = stopped, pc back at <code>start</code>, flags Z N C, <code>halted</code>, <code>fault</code> cleared. Set <code>start</code> at least 1 clock before <code>run</code></li>
          <li><strong>Host using the SRAM</strong>: takes 1 clock's fetch; the program that loses it tries again 4 clocks later, nothing breaks</li>
          <li><strong>Waiting</strong>: the pc stays, the same instruction is tried again every 4 clocks</li>
          <li><strong>Fault</strong>: bad instruction or another program's port &rarr; nothing done, program stops on it, <code>fault</code> = 1 until <code>run</code> = 0</li>
          <li><strong><code>PGET</code></strong> of captured time or received data clears the port's <code>ready</code>; status does not</li>
          <li><strong><code>WAIT</code> pins</strong>: 0&ndash;7 <code>uio</code>, 8&ndash;12 <code>ui[7:3]</code>, 13&ndash;18 <code>uo[7:2]</code></li>
        </ul>
        <ul>
          <li><strong>Stopped or faulted program</strong>: its ports get <code>cancel</code>, pins go to <code>idle</code>. Stopped (<code>run</code> = 0) also clears <code>ready</code>, <code>late</code>, <code>overrun</code>; a fault keeps them for the host to read. <code>HALT</code> leaves ports alone, so the last frame still goes out</li>
          <li><strong><code>PSET p, control, rs</code></strong>: rs bit 0 = cancel the port's jobs, bit 1 = clear <code>late</code> and <code>overrun</code></li>
          <li><strong><code>PULL rd, other</code></strong>: takes from the program's own RX FIFO, where other programs' <code>PUSH</code> lands. <code>WAIT</code> kind 7 waits for it. The host must not read an RX FIFO used this way</li>
          <li><strong><code>NOW rd, scale</code></strong> and <strong><code>WAIT time, rd, scale</code></strong>: use <code>now[scale+15:scale]</code>, the same slice as a port with that <code>scale</code></li>
        </ul>
      </td>
    </tr>
    <tr>
      <td><strong>Program memory</strong><br><code>cpu/program_sram.v</code></td>
      <td>
        IHP <strong>512 &times; 16</strong> SRAM, 1 read or write per clock, answer 1 clock later. Shared by all 4 programs. Only the host writes it.
      </td>
    </tr>
    <tr>
      <td><strong>Top level</strong><br><code>project.v</code></td>
      <td>
        <code>pin_in</code> + <code>timer</code> + CPU + <strong>8</strong> timed ports + pin layer.
        <ul>
          <li>The CPU sets each job: <code>t</code>, <code>data</code>, <code>period</code>, <code>count</code></li>
          <li>The host sets what stays fixed: <code>mode</code>, bit order, pins, <code>scale</code>, <code>trig_mode</code>, <code>idle</code>, owner</li>
          <li>No FIFOs yet: <code>PULL</code> and <code>PUSH</code> wait forever</li>
        </ul>
      </td>
    </tr>
  </tbody>
</table>
