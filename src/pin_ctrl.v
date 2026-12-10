`default_nettype none

module pin_ctrl(

    // inputs                      // from / what it is / why it exists
    input  wire [31:0] out_start,  // host / 4 bits per port, [3:0] port 0 ... [31:28] port 7 / first output pin a port drives (0–7 uio, 8–13 uo[7:2])
    input  wire [31:0] in_start,   // host / 4 bits per port, [3:0] port 0 ... [31:28] port 7 / first input pin a port reads (0–7 uio, 8–12 ui[7:3])
    input  wire [15:0] width,      // host / 2 bits per port, [1:0] port 0 ... [15:14] port 7 / pins a port uses at once: 1, 2, 4, 8
    input  wire [31:0] trig_sel,   // host / 4 bits per port, [3:0] port 0 ... [31:28] port 7 / input pin that says "act now" (SPI clock): the other device sets the pace
    input  wire [7:0]  out_en,     // host / 1 bit per port, bit 0 = port 0 / 1 = may drive pins; 0 keeps listen-only ports off the pins
    input  wire [7:0]  open_drain, // host / 1 bit per port, bit 0 = port 0 / 1 = only drain the wire to 0, never fill to 1; two chips on one wire can't fight (I2C), uio only
    input  wire [63:0] pin_out,    // timed ports / 8 bits per port, [7:0] port 0 ... [63:56] port 7 / what each port wants on its pins
    input  wire [7:0]  ui_sync,    // pin_in / synced ui pins, [7:3] = input pins 8–12, [2:0] host, unused here / what the outside world says
    input  wire [7:0]  uio_sync,   // pin_in / synced uio pins = input pins 0–7 / what the outside world says

    // outputs                     // to / what it is / why it exists
    output wire [63:0] pin_level,  // timed ports / 8 bits per port, [7:0] port 0 ... [63:56] port 7 / what each port hears, from its in_start pin up
    output wire [7:0]  trig_in,    // timed ports / 1 bit per port, bit 0 = port 0 / the trig_sel pin, so a port can step on its edges
    output wire [5:0]  uo_pins,    // uo_out[7:2] / output pins 8–13 / output-only pins, always push
    output wire [7:0]  uio_out,    // uio[7:0] / level on output pins 0–7 / what the two-way pins send
    output wire [7:0]  uio_oe      // uio[7:0] / 1 = pin sends, 0 = pin lets go / two-way pins must stop pushing to listen or for open drain

);


    wire [12:0] in_pins = {ui_sync[7:3], uio_sync[7:0]};   

    genvar p;
    generate
        // port 0 through 7 
        for (p = 0; p < 8; p = p + 1) begin : g_in
            assign pin_level[p*8 +: 8] = in_pins >> in_start[p*4 +: 4];
            assign trig_in[p] = in_pins[trig_sel[p*4 +: 4]];
        end
    endgenerate

    reg [13:0] out_val; 
    reg [13:0] out_drv; 
    reg [13:0] out_od; 

    integer j; // pin
    integer i; // port

    always @(*) begin
        out_val = 14'd0;
        out_drv = 14'd0;
        out_od  = 14'd0;

        for (j = 0; j < 14; j = j + 1) begin    // every output pin
            for (i = 0; i < 8; i = i + 1) begin // every port, 7 last so 7 wins
                if (out_en[i] && j >= out_start[i*4 +: 4] && j < out_start[i*4 +: 4] + (1 << width[i*2 +: 2])) begin
                    out_val[j] = pin_out[i*8 + j - out_start[i*4 +: 4]];
                    out_drv[j] = 1'b1;
                    out_od[j]  = open_drain[i];
                end
            end
        end

    end

    assign uo_pins = out_val[13:8];

    assign uio_out = out_val[7:0] & ~out_od[7:0];
    assign uio_oe  = out_drv[7:0] & ~(out_od[7:0] & out_val[7:0]);

    wire _unused = &{1'b0, ui_sync[2:0], out_drv[13:8], out_od[13:8]};

endmodule
