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
  wire         host_en, host_we;
  wire [8:0]   host_addr;
  wire [15:0]  host_wdata, host_rdata;
  wire [35:0]  cpu_start;
  wire [3:0]   cpu_run, cpu_flags, cpu_halted, cpu_fault;
  wire [15:0]  port_owner, port_mode, cfg_width, cfg_trig_mode;
  wire [31:0]  cfg_out_start, cfg_in_start, cfg_trig_sel;
  wire [23:0]  cfg_scale;
  wire [63:0]  cfg_idle;
  wire [7:0]   port_msb, cfg_out_en, cfg_open_drain;

  // between the CPU and the timed ports
  wire [15:0]  port_t;
  wire [127:0] port_data, port_period, port_rx;
  wire [39:0]  port_count;
  wire [7:0]   port_arm, port_cancel, port_rx_read, port_flag_clr;
  wire [7:0]   port_ready, port_late, port_overrun, port_busy, port_full;

  // between the timed ports and the pin layer
  wire [63:0]  port_pin_out, port_pin_level;
  wire [7:0]   port_trig_in;
  wire [5:0]   uo_pins;

  host_stub u_host (
      .clk       (clk),
      .rst_n     (rst_n),
      .cs_n      (ui_sync[0]),
      .sck       (ui_sync[1]),
      .mosi      (ui_sync[2]),
      .miso      (host_miso),
      .host_en   (host_en),
      .host_we   (host_we),
      .host_addr (host_addr),
      .host_wdata(host_wdata),
      .host_rdata(host_rdata),
      .start     (cpu_start),
      .run       (cpu_run),
      .port_owner(port_owner),
      .flags     (cpu_flags),
      .halted    (cpu_halted),
      .fault     (cpu_fault),
      .rx_data   (port_rx),
      .busy      (port_busy),
      .full      (port_full),
      .ready     (port_ready),
      .late      (port_late),
      .overrun   (port_overrun),
      .mode      (port_mode),
      .msb_first (port_msb),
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

  // CPU: 4 programs. No FIFOs yet, so PULL and PUSH wait forever
  wire [3:0]  tx_pop, rx_push, rx_pop;
  wire [15:0] rx_wdata;

  cpu u_cpu (
      .clk          (clk),
      .rst_n        (rst_n),
      .host_en      (host_en),
      .host_we      (host_we),
      .host_addr    (host_addr),
      .host_wdata   (host_wdata),
      .host_rdata   (host_rdata),
      .start        (cpu_start),
      .run          (cpu_run),
      .now          (time_now),
      .pins         ({uo_pins, ui_sync[7:3], uio_sync}),
      .tx_data      (64'd0),
      .tx_empty     (4'b1111),
      .tx_pop       (tx_pop),
      .rx_data      (64'd0),
      .rx_empty     (4'b1111),
      .rx_full      (4'b1111),
      .rx_push      (rx_push),
      .rx_pop       (rx_pop),
      .rx_wdata     (rx_wdata),
      .port_owner   (port_owner),
      .port_rx      (port_rx),
      .port_busy    (port_busy),
      .port_full    (port_full),
      .port_ready   (port_ready),
      .port_late    (port_late),
      .port_overrun (port_overrun),
      .port_t       (port_t),
      .port_arm     (port_arm),
      .port_data    (port_data),
      .port_period  (port_period),
      .port_count   (port_count),
      .port_rx_read (port_rx_read),
      .port_cancel  (port_cancel),
      .port_flag_clr(port_flag_clr),
      .flags        (cpu_flags),
      .halted       (cpu_halted),
      .fault        (cpu_fault)
  );

  // timed ports 0 through 7
  genvar p;
  generate
    for (p = 0; p < 8; p = p + 1) begin : g_port
      timed_port u_port (
          .clk      (clk),
          .rst_n    (rst_n),
          .arm      (port_arm[p]),
          .t        (port_t),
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
  wire _unused = &{ena, tx_pop, rx_push, rx_pop, rx_wdata, 1'b0};

endmodule
