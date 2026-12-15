`default_nettype none
`timescale 1ns / 1ps

module tb_pc (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [8:0] start,
    input  wire       stall,
    input  wire       jump,
    input  wire [8:0] target,
    output wire [8:0] pc_q
);
    pc u_pc (.clk(clk), .rst_n(rst_n), .start(start), .stall(stall), .jump(jump), .target(target), .pc(pc_q));
endmodule
