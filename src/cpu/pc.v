`default_nettype none

// program counter 
module pc (

    // inputs               // from / what it is / why it exists 
    input wire clk,
    input wire rst_n, 
    input wire [8:0] start, // host / address of the first instruction / to know where to start on reset 
    input wire stall,       // cpu.v / stop counter / to stay 
    input wire jump,        // cpu.v / 1 = go to target / loops and conditionals
    input wire [8:0] target,      // cpu.v / where to jump / loops and conditionals 

    // outputs              // to / what it is / why it exists 
    output reg [8:0] pc   // program memory / counter / instructions done orderly 

); 

    always @(posedge clk) begin
        if (!rst_n) begin 
            pc <= start;  
        end else if (stall) begin 
            pc <= pc; 
        end else if (jump) begin 
            pc <= target; 
        end else begin 
            pc <= pc + 9'd1; 
        end 
    end 


endmodule