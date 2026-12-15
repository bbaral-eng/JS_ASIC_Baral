; SPI controller, mode 0, 8 bits, MSB first, 6.25 MHz. Each byte from the host is sent, the byte that comes back is returned

SCK  = 8
MOSI = 9
CS   = 10
MISO = 8
HALF = 4                        ; clocks per half SCK
.port p2 mode=shift_out out=SCK  msb=1
.port p3 mode=shift_out out=MOSI msb=1
.port p4 mode=shift_in  in=MISO  msb=1
.port p5 mode=drive     out=CS   idle=1

        LDI  r1, HALF
        PSET p2, period, r1
        LDI  r1, 2*HALF
        PSET p3, period, r1
        PSET p4, period, r1
        LDI  r1, 16             ; 8 times up and down
        PSET p2, count, r1
        LDI  r1, 8
        PSET p3, count, r1
        PSET p4, count, r1
        SET  r1, 0xAAAA         ; 1010...: SCK
        PSET p2, data, r1
loop:   PULL r1
        SHL  r1, 8              ; MSB first starts at bit 15
        PSET p3, data, r1
        NOW  r0
        ADDI r0, 64             ; time for the next 8 instructions
        LDI  r2, 0
        PSET p5, data, r2
        PARM p5, r0             ; CS low
        ADDI r0, HALF
        PARM p3, r0             ; MOSI
        ADDI r0, HALF
        PARM p2, r0             ; SCK goes up in the middle of each MOSI bit
        PARM p4, r0             ; MISO read as SCK goes up
        ADDI r0, 16*HALF
        LDI  r2, 1
        PSET p5, data, r2
        PARM p5, r0             ; CS high
        ADDI r0, 8
        WAIT time, r0
        PGET r1, p4, data
        PUSH r1
        JMP  loop
