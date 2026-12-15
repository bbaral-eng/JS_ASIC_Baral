`default_nettype none


module timed_port (

    // inputs                       // from / what it is / why it exists 
    input  wire        clk,         // chip clock / n MHz tick / allows updates on rising edge 
    input  wire        rst_n,       // chip reset / 0 = reset / empties both slots, clears flags, pins go to idle
    input  wire        arm,         // CPU / 1 clock cycle-pulse / latch inputs and start job
    input  wire [15:0] t,           // CPU / time target / when to begin job 
    input  wire [15:0] data,        // CPU / bits to send / DRIVE, SHIFT_OUT; unused when reading
    input  wire [23:0] now,         // timer / current time / compared to t for job 
    input  wire [1:0]  mode,        // CPU / localparams listed below / different tasks for port 
    input  wire [4:0]  count,       // CPU / number of bits / 1-16 bits to send or recieve 
    input  wire [15:0] period,      // CPU / rate of sending data: t, t+period, t+2*period / spaces bits apart on one wire (baud rate)
    input  wire [7:0]  pin_level,   // pins / what is currently on pins / for SHIFT_IN and CAPTURE
    input  wire        msb_first,   // CPU / bit order / diff protocols send low/high bit first
    input  wire        trig_in,     // pin / outside clock / edges that step a triggered job
    input  wire        cancel,      // CPU / 1 = throw away current + waiting job, pins go to idle / frees a stuck CAPTURE, quiets a stopped program's pins
    input  wire        rx_read,     // CPU / 1 cycle-pulse / CPU took rx_data, sets ready back to 0
    input  wire        flag_clr,    // CPU / 1 cycle-pulse / clears late and overrun
    input  wire [2:0]  scale,       // config / time unit = 2^scale clocks / reaches slow speeds with 16-bit times
    input  wire [1:0]  width,       // config / pins used at once: 1, 2, 4, 8 / sends that many bits side by side on neighboring pins
    input  wire [1:0]  trig_mode,   // config / 0 = time; 1/2/3 = rising/falling/any edge of trig_in / follow another device's clock instead of t
    input  wire [7:0]  idle,        // config / pin_out level after reset and cancel / UART TX must rest at 1

    // outputs                      // to / what it is / why it exists
    output reg  [7:0]  pin_out,     // pins / levels being sent / the signal on the wire
    output reg         ready,       // CPU / 1 = result waiting in rx_data / CPU knows when to read
    output reg  [15:0] rx_data,     // CPU / bits read (SHIFT_IN) or edge time (CAPTURE) / the received result
    output reg         late,        // CPU / stays 1: a job started after its t (trig_mode 0 only) / warns of a missed time
    output reg         overrun,     // CPU / stays 1: new result came before the last was read / warns data was lost
    output wire        busy,        // CPU / 1 = a job is in the current slot / port is working
    output wire        full         // CPU / 1 = current + waiting slots both taken / next arm is ignored, CPU must wait
);

    localparam DRIVE     = 2'd0;
    localparam SHIFT_OUT = 2'd1;
    localparam SHIFT_IN  = 2'd2;
    localparam CAPTURE = 2'd3; 

    localparam SYNC_DELAY = 24'd2;  

    localparam TRIG_TIME = 2'd0;    
    localparam TRIG_RISE = 2'd1;    
    localparam TRIG_FALL = 2'd2;    
    localparam TRIG_BOTH = 2'd3;    

    // current slot: the job being done now
    reg        armed;
    reg [15:0] hold_t;
    reg [15:0] shift;
    reg [1:0]  hold_mode;
    reg [4:0]  hold_count;
    reg [15:0] hold_period;
    reg        hold_msb;
    reg        started;
    reg        pin_hold;            // pin_level[0] and trig_in from last clock, to spot a change
    reg        trig_hold;           

    // FIFO queue to prevent delays
    reg        next_armed;
    reg [15:0] next_hold_t;
    reg [15:0] next_shift;
    reg [1:0]  next_hold_mode;
    reg [4:0]  next_hold_count;
    reg [15:0] next_hold_period;
    reg        next_hold_msb;

    // time the port sees: 2 clocks back when reading pins (undoes pin_in), divided by 2^scale
    wire        rx_mode  = (hold_mode == SHIFT_IN) || (hold_mode == CAPTURE);
    wire [23:0] base     = rx_mode ? now - SYNC_DELAY : now;                 
    wire [23:0] scaled   = base >> scale;                                     
    wire [15:0] now_s    = scaled[15:0];                                      

    // due = current job acts this clock: its t has come, or its trig_in edge arrived
    wire [15:0] diff = now_s - hold_t;      // numeric view                   
    wire        rise      = trig_in && !trig_hold;                            
    wire        fall      = !trig_in && trig_hold;                            
    wire        trig_edge = (trig_mode == TRIG_RISE && rise) ||               
                            (trig_mode == TRIG_FALL && fall) ||               
                            (trig_mode == TRIG_BOTH && (rise || fall));       
    wire        time_mode = (trig_mode == TRIG_TIME);                         
    wire        go   = time_mode ? (!diff[15] || (hold_mode == CAPTURE && started)) : (hold_mode == CAPTURE || trig_edge);
    wire        due  = armed && go;                                           
    wire        last = (hold_count <= 5'd1);

    // when the current slot frees up, and which slot a new arm goes into
    wire        changed  = (pin_level[0] != pin_hold);                        
    wire        done     = due && ((hold_mode == CAPTURE) ? changed : (hold_mode == DRIVE || last));
    wire        free     = !armed || done;
    wire        refill   = next_armed || arm;
    wire        arm_next = arm && (next_armed ? free : !free);

    assign full = next_armed;
    assign busy = armed;                                                      

    // which bits go out next, and where read bits go in (width = pins at once)
    wire [4:0]  step        = 5'd1 << width;                                  
    wire [15:0] mask        = (16'd1 << step) - 16'd1;                        
    wire [15:0] in_bits     = {8'd0, pin_level} & mask;                       
    wire [15:0] out_word    = hold_msb ? shift >> (5'd16 - step) : shift;     
    wire [15:0] shifted_out = hold_msb ? shift << step : shift >> step;       
    wire [15:0] shifted_in  = hold_msb ? (shift << step) | in_bits            
                                       : (shift >> step) | (in_bits << (5'd16 - step));  
    wire        late_now    = due && time_mode && !started && (diff != 16'd0);  

    always @(posedge clk) begin
        if (!rst_n) begin
            armed      <= 1'b0;
            hold_t     <= 16'd0;
            shift      <= 16'd0;
            hold_mode  <= DRIVE;
            hold_count <= 5'd0;
            hold_period <= 16'd0;
            hold_msb   <= 1'b0;
            started    <= 1'b0;
            late       <= 1'b0;
            overrun    <= 1'b0;             
            pin_out    <= idle;             
            ready      <= 1'b0;
            rx_data    <= 16'd0;
            pin_hold   <= 1'b0;
            trig_hold  <= 1'b0;             
            next_armed       <= 1'b0;
            next_hold_t      <= 16'd0;
            next_shift       <= 16'd0;
            next_hold_mode   <= DRIVE;
            next_hold_count  <= 5'd0;
            next_hold_period <= 16'd0;
            next_hold_msb    <= 1'b0;
        end else begin
            pin_hold  <= pin_level[0];      
            trig_hold <= trig_in;           
            // do the current job's action for this clock
            if (due) begin
                if (hold_mode == SHIFT_IN) begin
                    shift <= shifted_in;
                    if (last) begin
                        rx_data <= shifted_in;
                    end else begin
                        hold_count <= hold_count - 5'd1;
                        hold_t     <= hold_t + hold_period;
                    end
                end else if (hold_mode == CAPTURE) begin
                    if (changed) begin
                        rx_data <= now_s;                               
                    end
                end else begin
                    pin_out <= out_word[7:0];                           
                    if (hold_mode == SHIFT_OUT && !last) begin
                        shift      <= shifted_out;                      
                        hold_count <= hold_count - 5'd1;
                        hold_t     <= hold_t + hold_period;
                    end
                end
            end
            if (due) begin
                started <= 1'b1;
            end
            // status flags: late, ready, overrun
            if (flag_clr) begin                                 
                late    <= 1'b0;                                
                overrun <= 1'b0;                                
            end                                                 
            if (late_now) begin
                late <= 1'b1;
            end
            if (rx_read) begin                                  
                ready <= 1'b0;
            end
            if (done && rx_mode) begin
                ready <= 1'b1;
                if (ready && !rx_read) begin                    
                    overrun <= 1'b1;                            
                end                                             
            end
            // current slot free: the waiting job moves up, or a new arm goes straight in
            if (free) begin
                armed      <= refill;
                next_armed <= 1'b0;
                started    <= 1'b0;
                if (refill) begin
                    hold_t      <= next_armed ? next_hold_t      : t;
                    shift       <= next_armed ? next_shift       : data;
                    hold_mode   <= next_armed ? next_hold_mode   : mode;
                    hold_count  <= next_armed ? next_hold_count  : count;
                    hold_period <= next_armed ? next_hold_period : period;
                    hold_msb    <= next_armed ? next_hold_msb    : msb_first;
                end
            end
            // new arm goes into the waiting slot
            if (arm_next) begin
                next_armed       <= 1'b1;
                next_hold_t      <= t;
                next_shift       <= data;
                next_hold_mode   <= mode;
                next_hold_count  <= count;
                next_hold_period <= period;
                next_hold_msb    <= msb_first;
            end
            if (cancel) begin                                   
                armed      <= 1'b0;                             
                next_armed <= 1'b0;                           
                pin_out    <= idle;
            end                                                 
        end
    end

endmodule
