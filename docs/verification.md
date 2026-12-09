# Verification

cocotb + Icarus. From `test/`:

<table>
  <thead>
    <tr>
      <th align="left">Test</th>
      <th align="left">Checks</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>test_reset</code></td>
      <td>All outputs 0 after reset</td>
    </tr>
    <tr>
      <td><code>test_port_drive_on_time</code></td>
      <td>Armed at <code>now</code> = 40 for <code>T</code> = 100 &rarr; pin rises at <code>now</code> = 101, not before</td>
    </tr>
    <tr>
      <td><code>test_port_drive_late_arm</code></td>
      <td>Armed at <code>now</code> &asymp; 150 for <code>T</code> = 100 &rarr; fires within 4 clocks</td>
    </tr>
    <tr>
      <td><code>test_shift_out_uart_frame</code></td>
      <td>10-bit UART frame (byte <code>0xB2</code>), period 8 &rarr; every bit on the pin for exactly its 8 clocks; pin holds stop bit after</td>
    </tr>
    <tr>
      <td><code>test_drive_ignores_count</code></td>
      <td>DRIVE with <code>count</code> = 10 &rarr; one level, no shifting</td>
    </tr>
    <tr>
      <td><code>test_shift_out_across_rollover</code></td>
      <td>4 bits from <code>T</code> = 65,530 &rarr; correct across the 16-bit rollover</td>
    </tr>
    <tr>
      <td><code>test_sample_exact_clock</code></td>
      <td>Input is 1 only at <code>now</code> = 50; SHIFT_IN count 1 at <code>T</code> = 50 reads 1 into <code>rx_data[15]</code>, sets <code>ready</code>, leaves the pin alone</td>
    </tr>
    <tr>
      <td><code>test_sample_reads_zero_and_read_clears_ready</code></td>
      <td>A 0 reading is stored; an arm leaves <code>ready</code>, <code>rx_read</code> clears it</td>
    </tr>
    <tr>
      <td><code>test_shift_in_uart_byte</code></td>
      <td>Byte <code>0xB2</code>, LSB first, period 8, sampled mid-bit &rarr; <code>rx_data[15:8]</code> = <code>0xB2</code>; <code>ready</code> only after the 8th bit; pin untouched</td>
    </tr>
    <tr>
      <td><code>test_shift_in_16_bits_exact_clocks</code></td>
      <td>count 16, each 1-bit on the pin only at its exact sample clock &rarr; <code>rx_data</code> = <code>0xA5C3</code>. Arm <code>data</code> = <code>0xFFFF</code> is fully shifted out. Catches early, late, or extra samples.</td>
    </tr>
    <tr>
      <td><code>test_capture_rising_edge</code></td>
      <td>Pin rises at 105 &rarr; <code>rx_data</code> = 105, pin untouched</td>
    </tr>
    <tr>
      <td><code>test_capture_idle_high_no_fake_edge</code></td>
      <td>Line idling at 1 gives no false edge when the port becomes due</td>
    </tr>
    <tr>
      <td><code>test_capture_ignores_edge_before_due</code></td>
      <td>Edge before <code>T</code> skipped; the next one caught</td>
    </tr>
    <tr>
      <td><code>test_capture_edge_on_due_clock</code></td>
      <td>Edge exactly at <code>T</code> is caught</td>
    </tr>
    <tr>
      <td><code>test_capture_is_one_shot</code></td>
      <td>Later edges don't overwrite the first</td>
    </tr>
    <tr>
      <td><code>test_capture_pulse_width</code></td>
      <td>Rise, read, re-arm, fall &rarr; width 25 clocks</td>
    </tr>
    <tr>
      <td><code>test_capture_across_rollover</code></td>
      <td>Correct across the 16-bit rollover</td>
    </tr>
    <tr>
      <td><code>test_capture_waits_past_half_the_timer</code></td>
      <td>Edge 40,000 clocks after <code>T</code> is still caught (no blind window after 32,768)</td>
    </tr>
    <tr>
      <td><code>test_hold_back_to_back_drive</code></td>
      <td>Two DRIVEs armed early both happen (one slot would lose the first)</td>
    </tr>
    <tr>
      <td><code>test_hold_third_arm_dropped_when_full</code></td>
      <td>3rd arm with both slots full is ignored</td>
    </tr>
    <tr>
      <td><code>test_hold_refill_on_finish_clock</code></td>
      <td>Arm on the exact clock a job ends lands correctly</td>
    </tr>
    <tr>
      <td><code>test_hold_each_job_keeps_its_period</code></td>
      <td>Queued job's period doesn't leak into the running one</td>
    </tr>
    <tr>
      <td><code>test_hold_back_to_back_shift_in</code></td>
      <td>Two UART bytes in a row; first result survives the next job moving up</td>
    </tr>
    <tr>
      <td><code>test_msb_shift_out_spi_byte</code></td>
      <td><code>0xB2</code> goes out <code>1 0 1 1 0 0 1 0</code></td>
    </tr>
    <tr>
      <td><code>test_msb_shift_in_byte</code></td>
      <td>MSB-first byte lands in <code>rx_data[7:0]</code></td>
    </tr>
    <tr>
      <td><code>test_msb_each_queued_job_keeps_its_order</code></td>
      <td>LSB job then MSB job, each in its own order</td>
    </tr>
    <tr>
      <td><code>test_late_stays_clear_when_on_time</code></td>
      <td>On-time jobs never set <code>late</code></td>
    </tr>
    <tr>
      <td><code>test_late_set_when_armed_after_t_and_sticky</code></td>
      <td>Late arm sets <code>late</code>, job still runs, flag stays, <code>flag_clr</code> clears it</td>
    </tr>
    <tr>
      <td><code>test_late_not_set_by_waiting_capture</code></td>
      <td>CAPTURE waiting 40 clocks for an edge is not late</td>
    </tr>
    <tr>
      <td><code>test_late_set_when_queued_job_passes_t</code></td>
      <td>Queued job whose <code>T</code> passed while waiting sets <code>late</code></td>
    </tr>
    <tr>
      <td><code>test_full_flag_and_dropped_arm</code></td>
      <td><code>full</code> with 2 jobs; a dropped arm changes nothing</td>
    </tr>
    <tr>
      <td><code>test_cancel_frees_a_stuck_capture</code></td>
      <td>CAPTURE on a quiet line + queued DRIVE; <code>cancel</code> empties both, DRIVE never fires, next arm works; <code>busy</code> follows</td>
    </tr>
    <tr>
      <td><code>test_overrun_set_only_when_result_unread</code></td>
      <td>2 results without a read &rarr; <code>overrun</code>; read between results &rarr; none</td>
    </tr>
    <tr>
      <td><code>test_idle_level_after_reset</code></td>
      <td><code>idle</code> = <code>0xFF</code> &rarr; pins high after reset</td>
    </tr>
    <tr>
      <td><code>test_capture_and_shift_in_use_the_same_pin_time</code></td>
      <td>Pin rises at 70, falls at 120: CAPTURE says 70; SHIFT_IN at 119 reads 1, at 120 reads 0</td>
    </tr>
    <tr>
      <td><code>test_scale_shift_out_in_units_of_8_clocks</code></td>
      <td><code>scale</code> 3: each bit lasts 16 clocks (period 2 units), starts at clock 8&middot;T + 1</td>
    </tr>
    <tr>
      <td><code>test_scale_capture_reports_units</code></td>
      <td><code>scale</code> 3: edge at clock 85 &rarr; <code>rx_data</code> = 10</td>
    </tr>
    <tr>
      <td><code>test_scale_waits_past_the_16_bit_horizon</code></td>
      <td><code>scale</code> 7: DRIVE 38,400 clocks ahead fires on time, not late</td>
    </tr>
    <tr>
      <td><code>test_trigger_shift_in_on_rising_edges</code></td>
      <td>4 bits on 4 rising <code>trig_in</code> edges, <code>T</code> ignored &rarr; <code>0b1101</code>; no LATE</td>
    </tr>
    <tr>
      <td><code>test_trigger_shift_out_on_falling_edges</code></td>
      <td>Each bit changes 1 clock after a falling edge is seen; nothing before the first</td>
    </tr>
    <tr>
      <td><code>test_group_4_pins_shift_out_lsb_and_msb</code></td>
      <td><code>width</code> 2: <code>0xB2</code> LSB-first = 2 then B; MSB-first = B then 2</td>
    </tr>
    <tr>
      <td><code>test_group_8_pins_shift_in_and_drive</code></td>
      <td><code>width</code> 3: beats <code>0x34</code>, <code>0x12</code> &rarr; <code>0x1234</code>; DRIVE <code>0xA5</code> sets all 8 pins</td>
    </tr>
  </tbody>
</table>
