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
        <strong>Two slots</strong>: current job + 1 waiting. Waiting moves up on the clock the current one ends; each keeps its own <code>period</code> and bit order. <code>busy</code> = current slot used. <code>full</code> = both used; another <code>arm</code> is ignored. <code>cancel</code> empties both; pin keeps its level.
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
          <li><code>idle</code>: <code>pin_out</code> after reset (UART TX = 1).</li>
        </ul>
        <strong>Bit order</strong> (<code>msb_first</code>): 0 = sends from the bottom of <code>data</code>, result at the top of <code>rx_data</code>. 1 = sends from the top, result at the bottom.
      </td>
    </tr>
    <tr>
      <td><strong>Top level</strong><br><code>project.v</code></td>
      <td>One port: <code>ui[0]</code> &rarr; <code>arm</code>, <code>ui[1]</code> &rarr; <code>data</code>, <code>uio[7:0]</code> &rarr; <code>t[7:0]</code>, <code>pin_out[0]</code> &rarr; <code>uo[0]</code>. DRIVE only. <code>uo[7:1]</code>, <code>uio_out</code>, <code>uio_oe</code> = 0.</td>
    </tr>
  </tbody>
</table>
