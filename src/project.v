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

  // host link stand-in (temporary until host SPI)
  wire         host_miso;
  wire [127:0] port_t, port_data, port_period, port_rx;
  wire [39:0]  port_count;
  wire [31:0]  cfg_out_start, cfg_in_start, cfg_trig_sel;
  wire [23:0]  cfg_scale;
  wire [15:0]  port_mode, cfg_width, cfg_trig_mode;
  wire [63:0]  cfg_idle, port_pin_out, port_pin_level;
  wire [7:0]   port_msb, port_arm, port_cancel, port_rx_read, port_flag_clr;
  wire [7:0]   cfg_out_en, cfg_open_drain, port_trig_in;
  wire [7:0]   port_ready, port_late, port_overrun, port_busy, port_full;

  host_stub u_host (
      .clk       (clk),
      .rst_n     (rst_n),
      .cs_n      (ui_sync[0]),
      .sck       (ui_sync[1]),
      .mosi      (ui_sync[2]),
      .miso      (host_miso),
      .rx_data   (port_rx),
      .busy      (port_busy),
      .full      (port_full),
      .ready     (port_ready),
      .late      (port_late),
      .overrun   (port_overrun),
      .t         (port_t),
      .data      (port_data),
      .period    (port_period),
      .mode      (port_mode),
      .count     (port_count),
      .msb_first (port_msb),
      .arm       (port_arm),
      .cancel    (port_cancel),
      .rx_read   (port_rx_read),
      .flag_clr  (port_flag_clr),
      .out_start (cfg_out_start),
      .in_start  (cfg_in_start),
      .trig_sel  (cfg_trig_sel),
      .width     (cfg_width),
      .out_en    (cfg_out_en),
      .open_drain(cfg_open_drain),
      .scale     (cfg_scale),
      .trig_mode (cfg_trig_mode),
      .idle      (cfg_idle)
  );

  // timed ports 0 through 7
  genvar p;
  generate
    for (p = 0; p < 8; p = p + 1) begin : g_port
      timed_port u_port (
          .clk      (clk),
          .rst_n    (rst_n),
          .arm      (port_arm[p]),
          .t        (port_t[p*16 +: 16]),
          .data     (port_data[p*16 +: 16]),
          .now      (time_now),
          .mode     (port_mode[p*2 +: 2]),
          .count    (port_count[p*5 +: 5]),
          .period   (port_period[p*16 +: 16]),
          .pin_level(port_pin_level[p*8 +: 8]),
          .msb_first(port_msb[p]),
          .trig_in  (port_trig_in[p]),
          .cancel   (port_cancel[p]),
          .rx_read  (port_rx_read[p]),
          .flag_clr (port_flag_clr[p]),
          .scale    (cfg_scale[p*3 +: 3]),
          .width    (cfg_width[p*2 +: 2]),
          .trig_mode(cfg_trig_mode[p*2 +: 2]),
          .idle     (cfg_idle[p*8 +: 8]),
          .pin_out  (port_pin_out[p*8 +: 8]),
          .ready    (port_ready[p]),
          .rx_data  (port_rx[p*16 +: 16]),
          .late     (port_late[p]),
          .overrun  (port_overrun[p]),
          .busy     (port_busy[p]),
          .full     (port_full[p])
      );
    end
  endgenerate

  // pin layer
  wire [5:0] uo_pins;

  pin_ctrl u_pin_ctrl (
      .out_start (cfg_out_start),
      .in_start  (cfg_in_start),
      .width     (cfg_width),
      .trig_sel  (cfg_trig_sel),
      .out_en    (cfg_out_en),
      .open_drain(cfg_open_drain),
      .pin_out   (port_pin_out),
      .ui_sync   (ui_sync),
      .uio_sync  (uio_sync),
      .pin_level (port_pin_level),
      .trig_in   (port_trig_in),
      .uo_pins   (uo_pins),
      .uio_out   (uio_out),
      .uio_oe    (uio_oe)
  );

  assign uo_out = {uo_pins, 1'b0, host_miso};

  // List all unused signals to prevent warnings
  wire _unused = &{ena, 1'b0};

endmodule
