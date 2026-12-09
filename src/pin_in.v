`default_nettype none


// read input pins (ears)
module pin_in (

    // inputs
    input wire clk,
    input wire rst_n,
    input wire [7:0] ui_in, // input only
    input wire [7:0] uio_in, // input side of bidirectional 

    // outputs
    output reg [7:0] ui_sync, 
    output reg [7:0] uio_sync

); 

    reg [7:0] ui_meta; 
    reg [7:0] uio_meta; 

    always @(posedge clk) begin
        if (!rst_n) begin 
            ui_meta <= 8'b00000000;
            uio_meta <= 8'b00000000;
            ui_sync <= 8'b00000000;
            uio_sync <= 8'b00000000;
        end else begin 
            ui_meta <= ui_in;
            ui_sync <= ui_meta;
            uio_meta <= uio_in; 
            uio_sync <= uio_meta; 
        end 
    end 
endmodule 