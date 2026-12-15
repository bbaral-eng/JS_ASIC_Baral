`default_nettype none

// store nums from ALU 
module regfile (
    // inputs                     // from / what it is / why it exists 

    input wire clk, 
    input wire [1:0] ctx,         // cpu.v / 1 of 4 programs running this clock (0-3) / picks that program's own r0-r3
    input wire [1:0] rd,          // decoder / 1st register named in the instruction (0-3 = r0-r3) / gets read, and wdata gets saved here
    input wire [1:0] rs,          // decoder / 2nd register named in the instruction (0-3 = r0-r3) / only gets read
    input wire we,                // cpu.v / 1 = save wdata into rd at the clock edge, 0 = save nothing / some instructions save nothing (JMP)
    input wire [15:0] wdata,      // cpu.v / number to save into rd / ALU answer, or from LDI, PULL, NOW, PGET

    // outputs                    // to / what it is / why it exists 

    output wire [15:0] rd_val,    // alu.v input a / number held in register rd / 1st number for the math
    output wire [15:0] rs_val     // alu.v input b / number held in register rs / 2nd number for the math
); 

    reg [15:0] regs [0:15];

    assign rd_val = regs[{ctx, rd}];
    assign rs_val = regs[{ctx, rs}];

    always @(posedge clk) begin
        if (we) regs[{ctx, rd}] <= wdata;
    end 

endmodule
