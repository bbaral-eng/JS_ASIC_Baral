`default_nettype none

module host_stub (

    input  wire         clk,
    input  wire         rst_n,
    input  wire         cs_n,
    input  wire         sck,
    input  wire         mosi,
    output wire         miso,

    input  wire [127:0] rx_data,
    input  wire [7:0]   busy,
    input  wire [7:0]   full,
    input  wire [7:0]   ready,
    input  wire [7:0]   late,
    input  wire [7:0]   overrun,

    output reg  [127:0] t,
    output reg  [127:0] data,
    output reg  [127:0] period,
    output reg  [15:0]  mode,
    output reg  [39:0]  count,
    output reg  [7:0]   msb_first,
    output reg  [7:0]   arm,
    output reg  [7:0]   cancel,
    output reg  [7:0]   rx_read,
    output reg  [7:0]   flag_clr,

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
            t          <= 128'd0;
            data       <= 128'd0;
            period     <= 128'd0;
            mode       <= 16'd0;
            count      <= 40'd0;
            msb_first  <= 8'd0;
            arm        <= 8'd0;
            cancel     <= 8'd0;
            rx_read    <= 8'd0;
            flag_clr   <= 8'd0;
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
            arm      <= 8'd0;
            cancel   <= 8'd0;
            rx_read  <= 8'd0;
            flag_clr <= 8'd0;

            if (sck_rise) begin
                shift_in  <= {shift_in[22:0], mosi};
                shift_out <= {shift_out[14:0], 1'b0};
            end

            if (cs_rise) begin
                case (field)
                    5'd0: t[p*16 +: 16]      <= d;
                    5'd1: data[p*16 +: 16]   <= d;
                    5'd2: period[p*16 +: 16] <= d;
                    5'd3: begin
                        mode[p*2 +: 2]  <= d[1:0];
                        count[p*5 +: 5] <= d[6:2];
                        msb_first[p]    <= d[7];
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
                    5'd6: begin
                        arm[p]      <= d[0];
                        cancel[p]   <= d[1];
                        rx_read[p]  <= d[2];
                        flag_clr[p] <= d[3];
                    end
                    5'd7: shift_out <= d[0] ? {11'd0, overrun[p], late[p], ready[p], full[p], busy[p]}
                                            : rx_data[p*16 +: 16];
                    default: ;
                endcase
            end
        end
    end

endmodule
