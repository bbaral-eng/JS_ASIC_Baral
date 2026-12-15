# Verification

cocotb + Icarus. From `test/`.

## Whole chip

`make -B` (`test.py`). Real pins only, so it also runs on the gate-level netlist. Programs and settings go in through the temporary host stand-in (`host_stub.v`); the programs then do the work.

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
      <td><code>test_program_loads_and_reads_back</code></td>
      <td>4 words written to slots 508&ndash;511 read back the same; nothing runs before <code>run</code></td>
    </tr>
    <tr>
      <td><code>test_4_programs_run_and_report</code></td>
      <td>4 programs at once: one sets a flag another waits for, one hits a bad instruction, one loops; <code>halted</code>, <code>fault</code>, <code>flags</code> right</td>
    </tr>
    <tr>
      <td><code>test_drive_on_time_on_chosen_pin</code></td>
      <td>Program arms port 3 &rarr; pin 10 rises at <code>T</code> + 1; no other pin moves</td>
    </tr>
    <tr>
      <td><code>test_uart_tx_115200_from_a_program</code></td>
      <td>3 bytes at 434 clocks per bit, received like a real UART; frames exactly 4340 clocks apart; never <code>late</code></td>
    </tr>
    <tr>
      <td><code>test_2_uarts_and_a_busy_program</code></td>
      <td>2 programs send at 2 different speeds. A busy third and a fourth that touches another's port (fault) move no edge</td>
    </tr>
    <tr>
      <td><code>test_stop_puts_pins_back_to_idle</code></td>
      <td><code>run</code> = 0 in the middle of a frame &rarr; line goes back to 1 and stays</td>
    </tr>
    <tr>
      <td><code>test_group_of_4_on_uio</code></td>
      <td><code>width</code> 2 at pin 4 &rarr; <code>0b1010</code> on <code>uio[7:4]</code> on the same clock, all 4 enabled</td>
    </tr>
    <tr>
      <td><code>test_same_t_two_ports_same_clock</code></td>
      <td>2 programs, 2 ports, same <code>T</code> &rarr; pins 9 and 13 both rise at <code>T</code> + 1</td>
    </tr>
    <tr>
      <td><code>test_i2c_open_drain_and_second_port_reads_sda</code></td>
      <td>Port 0 open-drain on pin 2 pulls low, then lets go; the program reads 0, then 1, through port 1 on the same pin</td>
    </tr>
    <tr>
      <td><code>test_spi_in_clocked_by_trig_sel_pin</code></td>
      <td>Port 4: data pin 10, clock pin 9, rising edges &rarr; <code>0xA5</code> MSB-first; the program reads the same byte</td>
    </tr>
    <tr>
      <td><code>test_square_wave_firmware</code></td>
      <td><code>square_wave.asm</code> assembled, placed at slot 40, run as program 2 &rarr; pin 8 changes exactly every 5000 clocks</td>
    </tr>
  </tbody>
</table>

## Firmware

`make -B COCOTB_TEST_MODULES=test_firmware`. The files in `firmware/` on the whole chip, with a model of the other device on the pins. The test plays the FIFOs until they exist, so this can't run on the gate-level netlist.

<table>
  <thead>
    <tr>
      <th align="left">Test</th>
      <th align="left">Checks</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>uart_tx_sends_with_no_gaps</code></td>
      <td>6 bytes exactly 4340 clocks apart, then one more after a pause; never <code>late</code></td>
    </tr>
    <tr>
      <td><code>uart_rx_hears_fast_slow_and_broken_senders</code></td>
      <td>Senders at normal speed, 3% fast, 3% slow; a frame without a stop bit is dropped, sets flag 3, the next one arrives</td>
    </tr>
    <tr>
      <td><code>uart_both_ways_at_once</code></td>
      <td>TX and RX as 2 programs at the same time</td>
    </tr>
    <tr>
      <td><code>spi_controller_talks_to_a_device</code></td>
      <td>5 bytes each way; CS high at rest; exactly 8 SCK pulses, 8 clocks apart</td>
    </tr>
    <tr>
      <td><code>i2c_write_to_a_device</code></td>
      <td>Bus quiet during setup; START, address, data, STOP; no answer &rarr; STOP, flag 0, next message fine. Again with a device that holds SCL low 700 clocks after every fall</td>
    </tr>
  </tbody>
</table>

## Assembler

`python -m pytest test_asm.py`. No simulator.

<table>
  <thead>
    <tr>
      <th align="left">Test</th>
      <th align="left">Checks</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>test_all_65536_words_come_back_the_same</code></td>
      <td>Every word &rarr; text &rarr; same word. Bad instructions are exactly the ones the decoder calls bad</td>
    </tr>
    <tr>
      <td><code>test_worked_out_by_hand</code></td>
      <td>30 instructions against words worked out from the table in <code>isa.md</code></td>
    </tr>
    <tr>
      <td><code>test_labels_..., test_set_..., test_names_..., test_port_lines, test_hex_...</code></td>
      <td>Labels both directions and at another start slot, <code>SET</code> size, names and math, <code>.port</code>, <code>.hex</code></td>
    </tr>
    <tr>
      <td><code>test_clear_..., test_errors_...</code></td>
      <td>30 kinds of mistake: the right message, every bad line named</td>
    </tr>
    <tr>
      <td><code>test_every_firmware_file_assembles</code></td>
      <td>All of <code>firmware/</code>, and together they fit in 512 slots</td>
    </tr>
  </tbody>
</table>

## CPU

`make -B TOPLEVEL=cpu COCOTB_TEST_MODULES=test_cpu`. The test plays the host, timer, pins, FIFOs and ports.

<table>
  <thead>
    <tr>
      <th align="left">Test</th>
      <th align="left">Checks</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>random_programs_match_the_model</code></td>
      <td>4 programs of random instructions with random inputs, compared every clock with the same CPU written in Python; all 16 types run</td>
    </tr>
    <tr>
      <td><code>host_...</code></td>
      <td>Host loads, reads back; host using the SRAM while programs run breaks nothing</td>
    </tr>
    <tr>
      <td><code>every_program_..., shared_program_..., waiting_program_...</code></td>
      <td>First instruction runs; own registers; a waiting program never slows another</td>
    </tr>
    <tr>
      <td><code>stop_...</code></td>
      <td>Stop acts at once, restart begins at <code>start</code>; stop and fault quiet only that program's ports</td>
    </tr>
    <tr>
      <td><code>data_instructions, branches_both_ways</code></td>
      <td>Constants, math, compare; every <code>BR</code> condition taken and not taken</td>
    </tr>
    <tr>
      <td><code>wait_..., slow_time_units</code></td>
      <td>Every <code>WAIT</code> kind waits and goes on; time across the wrap; scales 0&ndash;7</td>
    </tr>
    <tr>
      <td><code>pull_..., push_..., two_programs_...</code></td>
      <td>One number per <code>PULL</code>; <code>PUSH</code> to self and others; 2 programs pass numbers both ways</td>
    </tr>
    <tr>
      <td><code>port_..., program_cancels_...</code></td>
      <td><code>PSET</code>, <code>PARM</code>, <code>PGET</code>, control on all 8 ports; <code>PARM</code> waits while full</td>
    </tr>
    <tr>
      <td><code>another_programs_port_..., bad_instruction_...</code></td>
      <td>Fault: nothing done, program stays on that instruction</td>
    </tr>
  </tbody>
</table>

Its parts alone: <code>test_pc</code> (<code>TOPLEVEL=tb_pc</code>), <code>test_alu</code>, <code>test_regfile</code>, <code>test_decoder</code> (all 65536 instructions), <code>test_program_sram</code>.

## Pin layer

`make -B TOPLEVEL=pin_ctrl COCOTB_TEST_MODULES=test_pin_ctrl`

<table>
  <thead>
    <tr>
      <th align="left">Test</th>
      <th align="left">Checks</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>test_nothing_driven_by_default</code></td>
      <td><code>out_en</code> = 0 everywhere &rarr; no pin driven</td>
    </tr>
    <tr>
      <td><code>test_one_pin_on_uo</code></td>
      <td>Pin 9 &rarr; <code>uo_pins[1]</code>; only bit 0 counts at width 0</td>
    </tr>
    <tr>
      <td><code>test_one_pin_on_uio</code></td>
      <td>Pin 3 &rarr; <code>uio[3]</code>; driving 0 still enables the pin</td>
    </tr>
    <tr>
      <td><code>test_group_of_4_adjacent_pins</code></td>
      <td><code>width</code> 2 at pin 4 &rarr; pins 4&ndash;7</td>
    </tr>
    <tr>
      <td><code>test_group_of_8_crosses_uio_into_uo</code></td>
      <td><code>width</code> 3 at pin 4 &rarr; pins 4&ndash;7 (<code>uio</code>) and 8&ndash;11 (<code>uo</code>)</td>
    </tr>
    <tr>
      <td><code>test_group_cut_off_past_pin_13</code></td>
      <td>8 pins from pin 12 &rarr; only 12, 13</td>
    </tr>
    <tr>
      <td><code>test_highest_port_wins_a_shared_pin</code></td>
      <td>Ports 2 and 5 on pin 3 &rarr; port 5</td>
    </tr>
    <tr>
      <td><code>test_two_ports_on_neighbour_pins</code></td>
      <td>Ports on pins 8 and 9 both drive</td>
    </tr>
    <tr>
      <td><code>test_open_drain_pulls_low_or_lets_go</code></td>
      <td>0 &rarr; enabled, low; 1 &rarr; not enabled; normal neighbour unaffected</td>
    </tr>
    <tr>
      <td><code>test_open_drain_ignored_on_uo</code></td>
      <td><code>uo</code> pins can't let go: open-drain port on pin 10 pushes</td>
    </tr>
    <tr>
      <td><code>test_pin_level_slides_from_in_start</code></td>
      <td><code>in_start</code> 9 &rarr; bit 0 = pin 9 &hellip; bit 3 = pin 12, rest 0</td>
    </tr>
    <tr>
      <td><code>test_two_ports_read_one_pin</code></td>
      <td>I2C: driving port and a second port both hear pin 2</td>
    </tr>
    <tr>
      <td><code>test_trig_in_follows_trig_sel</code></td>
      <td><code>trig_in</code> = the <code>trig_sel</code> pin, <code>ui</code> and <code>uio</code></td>
    </tr>
    <tr>
      <td><code>test_host_pins_never_reach_ports</code></td>
      <td><code>ui[2:0]</code> never reach a port</td>
    </tr>
    <tr>
      <td><code>test_random_against_model</code></td>
      <td>400 random setups vs a Python model: every output, level, trigger</td>
    </tr>
  </tbody>
</table>

## Timed port

`make -B TOPLEVEL=timed_port COCOTB_TEST_MODULES=test_timed_port`

<table>
  <thead>
    <tr>
      <th align="left">Test</th>
      <th align="left">Checks</th>
    </tr>
  </thead>
  <tbody>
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
      <td><code>test_cancel_returns_pins_to_idle</code></td>
      <td><code>cancel</code> in the middle of a <code>SHIFT_OUT</code>; pins go to <code>idle</code> and stay there</td>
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
