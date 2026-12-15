; Square wave: one pin flips every HALF clocks, exactly (5000 = 5 kHz at 50 MHz)

OUT  = 8
HALF = 5000
.port p0 mode=drive out=OUT

        LDI  r1, 1              ; next level
        LDI  r2, 1
        SET  r3, HALF
        NOW  r0
        ADDI r0, 100            ; first edge, time to get ready
loop:   PSET p0, data, r1
        PARM p0, r0             ; waits while 2 edges are already queued
        ADD  r0, r3
        XOR  r1, r2
        JMP  loop
