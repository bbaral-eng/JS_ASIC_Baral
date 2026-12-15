`default_nettype none

module host_stub (

    input  wire         clk,
    input  wire         rst_n,
    input  wire         cs_n,
    input  wire         sck,
    input  wire         mosi,
    output wire         miso,

    output reg          host_en,
    output reg          host_we,
    output reg  [8:0]   host_addr,
    output reg  [15:0]  host_wdata,
    input  wire [15:0]  host_rdata,
    output reg  [35:0]  start,
    output reg  [3:0]   run,
    output reg  [15:0]  port_owner,
    input  wire [3:0]   flags,
    input  wire [3:0]   halted,
    input  wire [3:0]   fault,

    input  wire [127:0] rx_data,
    input  wire [7:0]   busy,
    input  wire [7:0]   full,
    input  wire [7:0]   ready,
    input  wire [7:0]   late,
    input  wire [7:0]   overrun,

    output reg  [15:0]  mode,
    output reg  [7:0]   msb_first,
    output reg  [31:0]  out_start,
    output reg  [31:0]  in_start,
    output reg  [31:0]  trig_sel,
    output reg  [15:0]  width,
    output reg  [7:0]   out_en,
    output reg  [7:0]   open_drain,
    output reg  [23:0]  scale,
    output reg  [15:0]  trig_mode,
    output reg  [63:0]  idle

);

    reg [23:0] shift_in;
    reg [15:0] shift_out;
    reg        sck_last;
    reg        cs_last;
    reg        reading;

    wire        sck_rise = sck & ~sck_last & ~cs_n;
    wire        cs_rise  = cs_n & ~cs_last;
    wire [4:0]  field    = shift_in[23:19];
    wire [2:0]  p        = shift_in[18:16];
    wire [15:0] d        = shift_in[15:0];

    assign miso = shift_out[15];

    always @(posedge clk) begin
        if (!rst_n) begin
            shift_in   <= 24'd0;
            shift_out  <= 16'd0;
            sck_last   <= 1'b0;
            cs_last    <= 1'b1;
            reading    <= 1'b0;
            host_en    <= 1'b0;
            host_we    <= 1'b0;
            host_addr  <= 9'd0;
            host_wdata <= 16'd0;
            start      <= 36'd0;
            run        <= 4'd0;
            port_owner <= 16'd0;
            mode       <= 16'd0;
            msb_first  <= 8'd0;
            out_start  <= 32'd0;
            in_start   <= 32'd0;
            trig_sel   <= 32'd0;
            width      <= 16'd0;
            out_en     <= 8'd0;
            open_drain <= 8'd0;
            scale      <= 24'd0;
            trig_mode  <= 16'd0;
            idle       <= 64'd0;
        end else begin
            sck_last <= sck;
            cs_last  <= cs_n;
            host_en  <= 1'b0;
            host_we  <= 1'b0;
            reading  <= host_en && !host_we;

            if (host_en) host_addr <= host_addr + 9'd1;
            if (reading) shift_out <= host_rdata;

            if (sck_rise) begin
                shift_in  <= {shift_in[22:0], mosi};
                shift_out <= {shift_out[14:0], 1'b0};
            end

            if (cs_rise) begin
                case (field)
                    5'd0: start[p[1:0]*9 +: 9] <= d[8:0];
                    5'd1: run                  <= d[3:0];
                    5'd2: port_owner           <= d;
                    5'd3: begin
                        mode[p*2 +: 2] <= d[1:0];
                        msb_first[p]   <= d[7];
                    end
                    5'd4: begin
                        out_start[p*4 +: 4] <= d[3:0];
                        in_start[p*4 +: 4]  <= d[7:4];
                        trig_sel[p*4 +: 4]  <= d[11:8];
                        width[p*2 +: 2]     <= d[13:12];
                        out_en[p]           <= d[14];
                        open_drain[p]       <= d[15];
                    end
                    5'd5: begin
                        scale[p*3 +: 3]     <= d[2:0];
                        trig_mode[p*2 +: 2] <= d[4:3];
                        idle[p*8 +: 8]      <= d[15:8];
                    end
                    5'd6: host_addr <= d[8:0];
                    5'd7: case (d[1:0])
                        2'd0:    shift_out <= rx_data[p*16 +: 16];
                        2'd1:    shift_out <= {11'd0, overrun[p], late[p], ready[p], full[p], busy[p]};
                        2'd2:    shift_out <= {4'd0, flags, fault, halted};
                        default: host_en   <= 1'b1;
                    endcase
                    5'd8: begin
                        host_en    <= 1'b1;
                        host_we    <= 1'b1;
                        host_wdata <= d;
                    end
                    default: ;
                endcase
            end
        end
    end

endmodule
