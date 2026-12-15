# Puts a program straight into the SRAM model, the way the host link will on the real chip.
# mem is the program_sram instance (dut itself when it is the top level).


def load_program(mem, words, start=0):
    cells = mem.sram.i_SRAM_1P_behavioral_bm_bist.memory
    for i, word in enumerate(words):
        cells[start + i].value = word
