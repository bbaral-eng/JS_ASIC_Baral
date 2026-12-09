/*
 * Copyright (c) 2024 Biplove Baral
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

module tt_um_bbaral_eng_protocol_emulator (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output

    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // input pins
  wire [7:0] ui_sync;
  wire [7:0] uio_sync;

  pin_in u_pin_in (
      .clk      (clk),
      .rst_n    (rst_n),
      .ui_in    (ui_in),
      .uio_in   (uio_in),
      .ui_sync  (ui_sync),
      .uio_sync (uio_sync)
  );

  // time counter
  wire [23:0] time_now;

  timer u_timer (
      .clk      (clk),
      .rst_n    (rst_n),
      .now      (time_now)
  );

  // timed port 0 (bring-up wiring until the CPU exists: ui[0] = arm, ui[1] = data, uio = t[7:0])
  wire [7:0] port0_out;
  wire port0_ready;
  wire [15:0] port0_rx;
  wire port0_late;
  wire port0_full;
  wire port0_overrun;
  wire port0_busy;

  timed_port u_port0 (
      .clk      (clk),
      .rst_n    (rst_n),
      .arm      (ui_sync[0]),
      .t        ({8'd0, uio_sync}),
      .data     ({15'd0, ui_sync[1]}),
      .now      (time_now),
      .mode     (2'd0),
      .count    (5'd1),
      .period   (16'd0),
      .pin_level(8'd0),
      .msb_first(1'b0),
      .trig_in  (1'b0),
      .cancel   (1'b0),
      .rx_read  (1'b0),
      .flag_clr (1'b0),
      .scale    (3'd0),
      .width    (2'd0),
      .trig_mode(2'd0),
      .idle     (8'd0),
      .pin_out  (port0_out),
      .ready    (port0_ready),
      .rx_data  (port0_rx),
      .late     (port0_late),
      .overrun  (port0_overrun),
      .busy     (port0_busy),
      .full     (port0_full)
  );

  assign uo_out  = {7'b0000000, port0_out[0]};
  assign uio_out = 8'b00000000;
  assign uio_oe  = 8'b00000000;

  // List all unused signals to prevent warnings
  wire _unused = &{ena, 1'b0, ui_sync, uio_sync, time_now, port0_ready, port0_rx, port0_late, port0_full, port0_overrun, port0_busy, port0_out[7:1]};

endmodule
