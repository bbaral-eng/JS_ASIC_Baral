`default_nettype none

module alu (
    // inputs               // from / what it is / why it exists 

    input wire [15:0] a,    // register / 1st num / to do arithemetic 
    input wire [15:0] b,    // register / 2nd num / to do arithemetic 
    input wire [2:0] fn,    // decoder / one of 8: ADD SUB AND OR XOR MOV SHL SHR / which math to do 
    input wire [3:0] sh,    // decoder / how many places to shift / only used by SHL and SHR

    // outputs              // to / what it is / why it exists 

    output reg [15:0] y,    // register / answer to arithmetic / gets saved into a register
    output wire z,          // cpu / 1 = answer is 0 / lets BR jump if the answer was 0
    output wire n,          // cpu / 1 = negative / top bit of 1 signifies negative as an answer 
    output reg c            // cpu / extra bit / catches overflow and the bit that gets shifted out
); 

    always @(*) begin
        c = 1'b0; 
        case (fn)
            3'd0: {c, y} = a+b;              // ADD
            3'd1: {c, y} = a-b;              // SUB
            3'd2: y = a&b;                   // AND       
            3'd3: y = a|b;                   // OR 
            3'd4: y = a^b;                   // XOR 
            3'd5: y = b;                     // MOV 
            3'd6: {c, y} = a << sh;          // SHL 
            3'd7: {y, c} = {a, 1'b0} >> sh;  // SHR 
        endcase 
    end 

    assign z = {y == 16'd0};
    assign n = y[15];

endmodule