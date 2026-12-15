`default_nettype none

module decoder (

    // inputs                   // from / what it is


    // bits    15–12    11–10    9–8    7–5    4    3–0
    //         0001      00      11     000    0    0000
    //         type     

    input wire [15:0] instr,     // SRAM / instruction being run this clock 

    // outputs                  // to / what it is 
    output reg [1:0] rd,        // regfile / 1st register number (0–3 = r0–r3)
    output reg [1:0] rs,        // regfile / 2nd register number (0–3 = r0–r3)
    output reg [2:0] fn,        // alu / which of the ALU's 8 operations to do
    output reg [3:0] sh,        // alu / how many places to shift (0–15)
    output reg [15:0] imm,      // cpu.v / number written inside the instruction (ex: LDI r0, 5), first 8 bits are 0 for padding 
    output reg [2:0] b_sel,     // cpu.v / which number goes into the ALU's b input
    output reg we,              // cpu.v / 1 = this instruction saves an answer into rd
    output reg set_zn,          // cpu.v / 1 = this instruction updates the z and n flags
    output reg set_c,           // cpu.v / 1 = this instruction updates the c flag
    output reg bad              // cpu.v / 1 = invalid instruction 

); 


    // NOTE: all types (first four bits of instr): 

    //  0 NOP, HALT    do nothing, stop this program
    //  1 ALU math     ADD SUB AND OR XOR MOV SHL SHR (fn picks which)
    //  2 LDI          put an 8-bit number in rd
    //  3 LUI          put an 8-bit number in the top half of rd
    //  4 ADDI         add a number to rd
    //  5 JMP          jump
    //  6 BR           jump only if a flag says so
    //  7 DJNZ         subtract 1 from rd, jump if not 0
    //  8 NOW          put the current time in rd
    //  9 WAIT         wait for a time, pin, FIFO or flag
    // 10 PULL         take a number from the host, or from another program, into rd
    // 11 PUSH         send rs to the host, or to another program
    // 12 PSET         set a port's data, period or bit count, or cancel its jobs
    // 13 PARM         start a port's job at time rs
    // 14 PGET         read a port's status, time or data into rd
    // 15 FLAG         set or clear a flag shared by all 4 programs

    always @(*) begin
        rd = instr[11:10];
        rs = instr[9:8];
        imm = {8'd0, instr[7:0]};
        sh = instr[3:0];
        fn = 3'd5;              // default of MOV
        b_sel = 3'd0;
        we = 1'b0;
        set_zn = 1'b0;
        set_c = 1'b0;
        bad = 1'b0;

        case (instr[15:12])
            4'd1: begin // ALU math
                // bits: 11 10   9  8   7  6  5   4   3  2  1  0
                //       [ rd ] [ rs ] [  fn   ] [nw] [   sh   ]
                fn = instr[7:5];
                we = ~instr[4];
                set_zn = 1'b1;
                set_c = 1'b1;
                bad = (instr[7:6] == 2'b11) ? (instr[9:8] != 2'd0) : (instr[3:0] != 4'd0);
            end
            4'd2: begin // LDI 
                // bits: 11 10   9  8   7  6  5  4  3  2  1  0
                //       [ rd ]  0  0  [        number        ]
                b_sel = 3'd1;
                we = 1'b1;
                bad = (instr[9:8] != 2'd0);
            end 
            4'd3: begin // LUI 
                // bits: 11 10   9  8   7  6  5  4  3  2  1  0
                //       [ rd ]  0  0  [        number        ]
                b_sel = 3'd2;
                we = 1'b1;
                bad = (instr[9:8] != 2'd0);
            end 
            4'd4: begin // ADDI 
                // bits: 11 10   9  8  7  6  5  4  3  2  1  0
                //       [ rd ] [           number           ]
                fn = 3'd0;
                imm = {{6{instr[9]}}, instr[9:0]};
                b_sel = 3'd1;
                we = 1'b1;
                set_zn = 1'b1;
                set_c = 1'b1;
            end 
            4'd5: begin // JMP 
                // bits: 11 10  9   8  7  6  5  4  3  2  1  0
                //        0  0  0  [         address         ]
                bad = (instr[11:9] != 3'd0);
            end 
            4'd6: begin // BR 
                // bits: 11 10  9   8  7  6  5  4  3  2  1  0
                //       [  cond ] [         address         ]
                bad = (instr[11:10] == 2'b11);
            end 
            4'd7: begin // DJNZ 
                // bits: 11 10   9   8  7  6  5  4  3  2  1  0
                //       [ rd ]  0  [         address         ]
                fn = 3'd1;
                imm = 16'd1;
                b_sel = 3'd1;
                we = 1'b1;
                bad = instr[9];
            end 
            4'd8: begin // NOW 
                // bits: 11 10   9  8  7   6  5  4   3  2  1  0
                //       [ rd ]  0  0  0  [ scale ]  0  0  0  0
                b_sel = 3'd3;
                we = 1'b1;
                bad = (instr[9:7] != 3'd0) || (instr[3:0] != 4'd0);
            end 
            4'd9: begin // WAIT 
                // bits: 11 10  9   8  7  6  5  4   3  2  1  0
                //       [  kind ] [     arg     ]  0  0  0  0
                rs = instr[8:7];
                case (instr[11:9])
                    3'd0:             bad = (instr[3:0] != 4'd0);                           // time: arg = [rs][scale]
                    3'd5, 3'd6:       bad = (instr[6:0] != 7'd0);                           // flag set, flag clear
                    3'd1, 3'd2:       bad = (instr[8:4] > 5'd18) || (instr[3:0] != 4'd0);   // pin high, pin low
                    default:          bad = (instr[8:0] != 9'd0);                           // 3 TX FIFO has data, 4 RX FIFO has room, 7 RX FIFO has data
                endcase 
            end 
            4'd10: begin // PULL 
                // bits: 11 10   9       8  7  6  5  4  3  2  1  0
                //       [ rd ] [other]  0  0  0  0  0  0  0  0  0
                b_sel = 3'd4;
                we = 1'b1;
                bad = (instr[8:0] != 9'd0);
            end 
            4'd11: begin // PUSH 
                // bits: 11 10   9       8  7   6  5  4  3  2  1  0
                //       [ rs ] [other] [prog]  0  0  0  0  0  0  0
                rs = instr[11:10];
                bad = (instr[6:0] != 7'd0) || (!instr[9] && instr[8:7] != 2'd0);
            end 
            4'd12: begin // PSET 
                // bits: 11 10  9   8  7    6  5   4  3  2  1  0
                //       [  port ] [field] [ rs ]  0  0  0  0  0
                rs = instr[6:5];
                bad = (instr[4:0] != 5'd0);
            end 
            4'd13: begin // PARM 
                // bits: 11 10  9   8  7   6  5  4  3  2  1  0
                //       [  port ] [ rs ]  0  0  0  0  0  0  0
                rs = instr[8:7];
                bad = (instr[6:0] != 7'd0);
            end 
            4'd14: begin // PGET 
                // bits: 11 10  9   8  7    6  5   4  3  2  1  0
                //       [  port ] [field] [ rd ]  0  0  0  0  0
                rd = instr[6:5];
                b_sel = 3'd5;
                we = 1'b1;
                set_zn = 1'b1;
                bad = (instr[8:7] == 2'd3) || (instr[4:0] != 5'd0);
            end 
            4'd15: begin // FLAG 
                // bits: 11 10   9  8   7  6  5  4  3  2  1  0
                //       [ op ] [flag]  0  0  0  0  0  0  0  0
                bad = instr[11] || (instr[7:0] != 8'd0);
            end 
            default: begin // 0: NOP, HALT 
                // bits: 11 10  9  8  7  6  5  4  3  2  1   0
                //        0  0  0  0  0  0  0  0  0  0  0  [h]
                bad = (instr[11:1] != 11'd0);
            end 

        endcase 
    end 

endmodule