; UART transmit, 8N1, 115200 baud. Sends every byte the host puts in this program's TX FIFO

TX  = 8
BIT = 434                       ; 50 MHz / 115200
.port p0 mode=shift_out out=TX idle=1

        SET  r1, BIT
        PSET p0, period, r1
        LDI  r1, 10             ; start + 8 data + stop
        PSET p0, count, r1
        SET  r3, 10*BIT         ; one frame
        NOW  r0                 ; r0 = T, start of the next frame
loop:   PULL r1
        NOW  r2
        SUB  r2, r0             ; r2 = now - T
        BR   N, send            ; T still ahead: no gap between frames
        NOW  r0                 ; line went idle: start over from now
        ADDI r0, 64
send:   SHL  r1, 1              ; start bit 0 at the bottom
        ADDI r1, -512           ; stop bit 1 on top
        PSET p0, data, r1
        PARM p0, r0
        ADD  r0, r3
        JMP  loop
