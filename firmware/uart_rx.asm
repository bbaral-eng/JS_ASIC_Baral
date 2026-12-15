; UART receive, 8N1, 115200 baud. Every byte goes to the host. Flag 3 = a frame had no stop bit

RX  = 8
BIT = 434                       ; 50 MHz / 115200
.port p1 mode=shift_in in=RX

        SET  r1, BIT
        PSET p1, period, r1
        LDI  r1, 9              ; 8 data + stop
        PSET p1, count, r1
        SET  r3, BIT + BIT/2    ; start edge to the middle of the first data bit
loop:   WAIT high, RX
        WAIT low, RX            ; start bit
        NOW  r0
        ADD  r0, r3
        PARM p1, r0             ; 9 bits, each in its middle
        SET  r2, 8*BIT + 8
        ADD  r2, r0             ; just after the last one
        WAIT time, r2
        PGET r1, p1, data       ; stop in bit 15, data in 14..7
        SHL  r1, 1              ; C = stop bit
        BR   !C, bad
        SHR  r1, 8
        PUSH r1
        JMP  loop
bad:    FLAG set, 3
        JMP  loop
