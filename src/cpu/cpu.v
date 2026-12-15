`default_nettype none

module cpu (


    // inputs                               // from / what it is / why it exists 
    input wire clk, 
    input wire rst_n,                       
    input wire host_en,                    // host / 1 = host using SRAM this clock / SRAM does one thing per clock, so the host and the programs can't use it at the same time
    input wire host_we,                    // host / 1 = write, 0 = read / host needs to write programs, and also read them back
    input wire [8:0] host_addr,            // host / which slot (0-511) from SRAM the instruction is held / each instruction has to go into its own slot
    input wire [15:0] host_wdata,          // host / instruction to write / SRAM has no program in it at power-on
    input wire [35:0] start,               // host / 9 bits per program, [8:0] program 0 ... [35:27] program 3 / each program begins at its own slot
    input wire [3:0] run,                  // host / 1 bit per program, 1 = may run, 0 = stopped and back at its start slot / host loads a program first, then lets it go
    input wire [23:0] now,                 // timer.v / current time / NOW and WAIT time
    input wire [18:0] pins,                // pin_in.v / level on pin 0-7 uio, 8-12 ui[7:3], 13-18 uo[7:2] / WAIT pin high, WAIT pin low
    input wire [63:0] tx_data,             // TX FIFOs / 16 bits per program, [15:0] program 0 ... [63:48] program 3 / number PULL takes
    input wire [3:0] tx_empty,             // TX FIFOs / 1 bit per program, 1 = nothing to take / PULL has to wait
    input wire [3:0] rx_full,              // RX FIFOs / 1 bit per program, 1 = no room / PUSH has to wait
    input wire [63:0] rx_data,             // RX FIFOs / 16 bits per program, [15:0] program 0 ... [63:48] program 3 / number from another program that PULL takes
    input wire [3:0] rx_empty,             // RX FIFOs / 1 bit per program, 1 = nothing to take / PULL from another program has to wait
    input wire [15:0] port_owner,          // host / 2 bits per port, [1:0] port 0 ... [15:14] port 7, number of the program that may use it / programs can't disturb each other's ports
    input wire [127:0] port_rx,            // timed ports / 16 bits per port, [15:0] port 0 ... [127:112] port 7, received data or captured time / PGET reads it
    input wire [7:0] port_busy,            // timed ports / 1 bit per port, 1 = doing a job / PGET status bit 0
    input wire [7:0] port_full,            // timed ports / 1 bit per port, 1 = current and waiting job both taken / PARM has to wait, PGET status bit 1
    input wire [7:0] port_ready,           // timed ports / 1 bit per port, 1 = unread result in port_rx / PGET status bit 2
    input wire [7:0] port_late,            // timed ports / 1 bit per port, 1 = a job started after its time / PGET status bit 3
    input wire [7:0] port_overrun,         // timed ports / 1 bit per port, 1 = a result was lost / PGET status bit 4


    // outputs                               // to / what it is / why it exists 

    output wire [15:0] host_rdata,         // host / instruction read from slot host_addr / host checks the program was written correctly
    output wire [3:0] tx_pop,              // TX FIFOs / 1 bit per program, 1 clock long, 1 = number was taken / FIFO moves to the next number
    output wire [3:0] rx_push,             // RX FIFOs / 1 bit per program, 1 clock long, 1 = save rx_wdata / PUSH sends a number
    output wire [3:0] rx_pop,              // RX FIFOs / 1 bit per program, 1 clock long, 1 = the program took the number / FIFO moves to the next number
    output wire [15:0] rx_wdata,           // RX FIFOs / number to save, same wires to all 4 / only the FIFO with rx_push = 1 saves it
    output wire [15:0] port_t,             // timed ports / time to start the job, same wires to all 8 / only the port with port_arm = 1 takes it
    output wire [7:0] port_arm,            // timed ports / 1 bit per port, 1 clock long / PARM starts a job
    output reg [127:0] port_data,          // timed ports / 16 bits per port, [15:0] port 0 ... [127:112] port 7 / PSET data: bits to send
    output reg [127:0] port_period,        // timed ports / 16 bits per port, [15:0] port 0 ... [127:112] port 7 / PSET period: time between bits
    output reg [39:0] port_count,          // timed ports / 5 bits per port, [4:0] port 0 ... [39:35] port 7 / PSET count: number of bits
    output wire [7:0] port_rx_read,        // timed ports / 1 bit per port, 1 = port_rx was read, or the port's program is stopped / port sets ready back to 0
    output wire [7:0] port_cancel,         // timed ports / 1 bit per port, 1 = throw away its jobs, pins go to idle / a stopped or faulted program leaves nothing running
    output wire [7:0] port_flag_clr,       // timed ports / 1 bit per port, 1 = clear late and overrun / a program can start fresh after an error
    output reg [3:0] flags,                // host / the 4 flags shared by all programs / programs signal each other and the host
    output reg [3:0] halted,               // host / 1 bit per program, 1 = reached HALT / host knows the program is finished
    output reg [3:0] fault                 // host / 1 bit per program, 1 = stopped by a bad instruction or another program's port / host knows something went wrong

); 

    reg [1:0] ctx;          // counter 
    reg fetched;
    wire [35:0] pcs;        // slot to read 
    wire [15:0] instr;      // instruction being run this clock
    wire jump; 
    wire [8:0] target = instr[8:0]; 
    wire hold;              // 1 = the program running this clock stays on its instruction


    // since SRAM answers one clock after ask 
    wire [1:0] next_ctx;     
    assign next_ctx = ctx + 2'd1; 

    wire [8:0] fetch_addr = pcs[next_ctx*9 +: 9]; // slot number of the program that runs next
    wire [8:0] sram_addr;   
    assign sram_addr = (host_en == 1) ? (host_addr) : fetch_addr; // decude whether host or the program uses SRAM address

    // connect sram
    program_sram u_sram (
        .clk  (clk), 
        .en (rst_n), 
        .we (host_en & host_we), 
        .addr (sram_addr), 
        .wdata (host_wdata),
        .rdata (instr)
    );


    genvar p; 
    generate
        for (p = 0; p < 4; p = p + 1) begin : g_pc 
            pc u_pc ( 
                .clk (clk),
                .rst_n (rst_n && run[p]),
                .jump (jump),
                .target (target),
                .pc (pcs[p*9 +: 9]),
                .start (start[p*9 +: 9]), 
                .stall ((ctx != p) || hold)
            ); 
        end 
    endgenerate

    assign host_rdata = instr; 

    always @(posedge clk) begin 
        if (!rst_n) begin 
            ctx <= 2'd0; 
            fetched <= 1'b0;
        end else begin 
            ctx <= ctx + 2'd1;
            fetched <= run[next_ctx] && !host_en;
        end 
    end

    localparam SYS  = 4'd0;
    localparam JMP  = 4'd5;
    localparam BR   = 4'd6;
    localparam DJNZ = 4'd7;
    localparam WAIT = 4'd9;
    localparam PULL = 4'd10;
    localparam PUSH = 4'd11;
    localparam PSET = 4'd12;
    localparam PARM = 4'd13;
    localparam PGET = 4'd14;
    localparam FLAG = 4'd15;

    wire [3:0] op    = instr[15:12];
    wire [2:0] port  = instr[11:9];
    wire [1:0] field = instr[8:7];

    wire [1:0]  rd, rs;
    wire [2:0]  fn, b_sel;
    wire [3:0]  sh;
    wire [15:0] imm;
    wire        we, set_zn, set_c, bad;

    decoder u_decoder (
        .instr  (instr),
        .rd     (rd),
        .rs     (rs),
        .fn     (fn),
        .sh     (sh),
        .imm    (imm),
        .b_sel  (b_sel),
        .we     (we),
        .set_zn (set_zn),
        .set_c  (set_c),
        .bad    (bad)
    );

    wire        finish;
    wire [15:0] rd_val, rs_val, y;
    wire        alu_z, alu_n, alu_c;

    regfile u_regfile (
        .clk    (clk),
        .ctx    (ctx),
        .rd     (rd),
        .rs     (rs),
        .we     (we && finish),
        .wdata  (y),
        .rd_val (rd_val),
        .rs_val (rs_val)
    );

    wire [15:0] status   = {11'd0, port_overrun[port], port_late[port], port_ready[port], port_full[port], port_busy[port]};
    wire [15:0] port_val = (field == 2'd0) ? status : port_rx[port*16 +: 16];

    wire [23:0] now_scaled = now >> instr[6:4];
    wire [15:0] time_now   = now_scaled[15:0];

    reg [15:0] b;
    always @(*) begin
        case (b_sel)
            3'd1:    b = imm;
            3'd2:    b = {imm[7:0], rd_val[7:0]};
            3'd3:    b = time_now;
            3'd4:    b = instr[9] ? rx_data[ctx*16 +: 16] : tx_data[ctx*16 +: 16];
            3'd5:    b = port_val;
            default: b = rs_val;
        endcase
    end

    alu u_alu (
        .a  (rd_val),
        .b  (b),
        .fn (fn),
        .sh (sh),
        .y  (y),
        .z  (alu_z),
        .n  (alu_n),
        .c  (alu_c)
    );

    reg [3:0] z, n, c;

    reg cond;
    always @(*) begin
        case (instr[11:10])
            2'd0:    cond = z[ctx];
            2'd1:    cond = c[ctx];
            default: cond = n[ctx];
        endcase
    end

    assign jump = (op == JMP) || (op == BR && cond != instr[9]) || (op == DJNZ && !alu_z);

    wire [1:0]  dest      = instr[9] ? instr[8:7] : ctx;
    wire [15:0] time_diff = time_now - rs_val;

    reg waiting;
    always @(*) begin
        case (op)
            WAIT: case (instr[11:9])
                3'd0:    waiting = time_diff[15];
                3'd1:    waiting = !pins[instr[8:4]];
                3'd2:    waiting = pins[instr[8:4]];
                3'd3:    waiting = tx_empty[ctx];
                3'd4:    waiting = rx_full[ctx];
                3'd5:    waiting = !flags[instr[8:7]];
                3'd6:    waiting = flags[instr[8:7]];
                default: waiting = rx_empty[ctx];
            endcase
            PULL:    waiting = instr[9] ? rx_empty[ctx] : tx_empty[ctx];
            PUSH:    waiting = rx_full[dest];
            PARM:    waiting = port_full[port];
            default: waiting = 1'b0;
        endcase
    end

    wire port_op = (op == PSET) || (op == PARM) || (op == PGET);
    wire wrong   = bad || (port_op && port_owner[port*2 +: 2] != ctx);
    wire live    = fetched && run[ctx] && !halted[ctx] && !fault[ctx];
    wire halt    = (op == SYS) && instr[0];

    assign finish = live && !wrong && !waiting;
    assign hold   = !finish || halt;

    integer i;
    always @(posedge clk) begin
        for (i = 0; i < 4; i = i + 1) begin
            if (!rst_n || !run[i]) begin
                z[i]      <= 1'b0;
                n[i]      <= 1'b0;
                c[i]      <= 1'b0;
                halted[i] <= 1'b0;
                fault[i]  <= 1'b0;
            end else if (ctx == i) begin
                if (finish && set_zn) begin
                    z[i] <= alu_z;
                    n[i] <= alu_n;
                end
                if (finish && set_c) c[i] <= alu_c;
                if (finish && halt)  halted[i] <= 1'b1;
                if (live && wrong)   fault[i]  <= 1'b1;
            end
        end
    end

    assign tx_pop   = (finish && op == PULL && !instr[9]) ? 4'd1 << ctx  : 4'd0;
    assign rx_pop   = (finish && op == PULL && instr[9])  ? 4'd1 << ctx  : 4'd0;
    assign rx_push  = (finish && op == PUSH)              ? 4'd1 << dest : 4'd0;
    assign port_arm = (finish && op == PARM)              ? 8'd1 << port : 8'd0;
    assign rx_wdata = rs_val;
    assign port_t   = rs_val;

    genvar q;
    generate
        for (q = 0; q < 8; q = q + 1) begin : g_port
            wire [1:0] owner = port_owner[q*2 +: 2];
            wire       mine  = finish && port == q;
            wire       ctrl  = mine && op == PSET && field == 2'd3;
            assign port_rx_read[q]  = !run[owner] || (mine && op == PGET && field != 2'd0);
            assign port_flag_clr[q] = !run[owner] || (ctrl && rs_val[1]);
            assign port_cancel[q]   = !run[owner] || fault[owner] || (ctrl && rs_val[0]);
        end
    endgenerate

    always @(posedge clk) begin
        if (!rst_n) begin
            port_data   <= 128'd0;
            port_period <= 128'd0;
            port_count  <= 40'd0;
            flags       <= 4'd0;
        end else if (finish && op == PSET) begin
            case (field)
                2'd0:    port_data[port*16 +: 16]   <= rs_val;
                2'd1:    port_period[port*16 +: 16] <= rs_val;
                2'd2:    port_count[port*5 +: 5]    <= rs_val[4:0];
                default: ;
            endcase
        end else if (finish && op == FLAG) begin
            flags[instr[9:8]] <= instr[10];
        end
    end

endmodule
