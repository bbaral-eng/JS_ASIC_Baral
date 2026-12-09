`default_nettype none

// free-running time counter
module timer (

    // inputs
    input wire clk,
    input wire rst_n,

    // output 
    output reg [23:0] now
); 

    always @(posedge clk) begin
        if (!rst_n) begin
            now <= 24'd0; 
        end else begin 
            now <= now + 24'd1;
        end 
    end 
    
endmodule 