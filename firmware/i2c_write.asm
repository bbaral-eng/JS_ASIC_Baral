; I2C controller, write, 100 kHz. Needs pull-ups on both wires.
; The host sends 16-bit numbers: byte in bits 15..8, bit 0 = 1 on the last one. The first byte is address * 2.
; Flag 0 = somebody did not answer (NACK)

SCL = 0
SDA = 1
Q   = 125                       ; a quarter of a bit
.port p0 mode=drive    out=SCL open_drain=1 idle=1
.port p1 mode=drive    out=SDA open_drain=1 idle=1
.port p2 mode=shift_in in=SDA

        LDI  r2, 1
        PSET p2, count, r2
idle:   PULL r1
        NOW  r0
        ADDI r0, 64
        LDI  r2, 0
        PSET p1, data, r2
        PARM p1, r0             ; START: SDA falls while SCL is high
        ADDI r0, 2*Q
        PSET p0, data, r2
        PARM p0, r0
byte:   LDI  r3, 8
bit:    SHL  r1, 1              ; C = next bit
        LDI  r2, 0
        BR   !C, put
        LDI  r2, 1
put:    ADDI r0, Q
        PSET p1, data, r2
        PARM p1, r0             ; SDA changes while SCL is low
        ADDI r0, Q
        LDI  r2, 1
        PSET p0, data, r2
        PARM p0, r0             ; let SCL go up
        WAIT time, r0
        WAIT high, SCL          ; the other chip may hold it low
        NOW  r0
        ADDI r0, 2*Q
        LDI  r2, 0
        PSET p0, data, r2
        PARM p0, r0             ; SCL falls
        DJNZ r3, bit

        ADDI r0, Q              ; 9th clock: the other chip answers
        LDI  r2, 1
        PSET p1, data, r2
        PARM p1, r0             ; let go of SDA
        ADDI r0, Q
        PSET p0, data, r2
        PARM p0, r0
        WAIT time, r0
        WAIT high, SCL
        NOW  r0
        ADDI r0, Q
        PARM p2, r0             ; read SDA in the middle
        ADDI r0, Q
        LDI  r2, 0
        PSET p0, data, r2
        PARM p0, r0
        WAIT time, r0
        PGET r2, p2, data       ; 0 = ACK
        BR   !Z, nack
        SHL  r1, 8              ; C = this was the last byte
        BR   C, stop
        PULL r1
        NOW  r0
        JMP  byte

nack:   FLAG set, 0
skip:   SHL  r1, 8              ; throw away the rest of this message
        BR   C, stop
        PULL r1
        SHL  r1, 8
        JMP  skip

stop:   ADDI r0, Q
        LDI  r2, 0
        PSET p1, data, r2
        PARM p1, r0
        ADDI r0, Q
        LDI  r2, 1
        PSET p0, data, r2
        PARM p0, r0
        WAIT time, r0
        WAIT high, SCL          ; may still be held low here too
        NOW  r0
        ADDI r0, 2*Q
        PSET p1, data, r2
        PARM p1, r0             ; STOP: SDA rises while SCL is high
        ADDI r0, 2*Q
        WAIT time, r0
        JMP  idle
