`default_nettype none

module program_sram (
    // inputs                     // from / what it is / why it exists 

    input wire clk, 
    input wire en,                // cpu.v / 1 = read or write this clock, 0 = do nothing / off during reset
    input wire we,                // cpu.v / 1 = write wdata, 0 = read / only the host writes programs
    input wire [8:0] addr,        // cpu.v / slot number (0-511) / which instruction to read or write
    input wire [15:0] wdata,      // cpu.v / instruction to write / program coming from the host

    // outputs                    // to / what it is / why it exists 

    output wire [15:0] rdata      // cpu.v / instruction from slot addr, 1 clock after asking / goes to decoder.v
); 

    RM_IHPSG13_1P_512x16_c2_bm_bist sram (
        .A_CLK      (clk),
        .A_MEN      (en),
        .A_WEN      (we),
        .A_REN      (~we),
        .A_ADDR     (addr),
        .A_DIN      (wdata),
        .A_DLY      (1'b1),
        .A_DOUT     (rdata),
        .A_BM       (16'hFFFF),
        .A_BIST_CLK (1'b0),
        .A_BIST_EN  (1'b0),
        .A_BIST_MEN (1'b0),
        .A_BIST_WEN (1'b0),
        .A_BIST_REN (1'b0),
        .A_BIST_ADDR(9'd0),
        .A_BIST_DIN (16'd0),
        .A_BIST_BM  (16'd0)
    );

endmodule
