# Firmware

Example programs. Each `.port` line says which port and pins it uses. How to write one: [tools/README.md](../tools/README.md).

<table>
  <thead>
    <tr><th align="left">File</th><th align="left">Words</th><th align="left">Does</th><th align="left">Pins</th></tr>
  </thead>
  <tbody>
    <tr><td><code>square_wave.asm</code></td><td>11</td><td>One pin changes every 5000 clocks</td><td>out 8</td></tr>
    <tr><td><code>uart_tx.asm</code></td><td>20</td><td>Sends bytes from the host, 115200 baud, no gaps</td><td>TX out 8</td></tr>
    <tr><td><code>uart_rx.asm</code></td><td>24</td><td>Receives bytes for the host, 115200 baud. Flag 3 = missing stop bit</td><td>RX in 8</td></tr>
    <tr><td><code>spi_controller.asm</code></td><td>35</td><td>Mode 0, 8 bits, 6.25 MHz, sends and receives</td><td>SCK out 8, MOSI out 9, CS out 10, MISO in 8</td></tr>
    <tr><td><code>i2c_write.asm</code></td><td>78</td><td>Writes to a device, 100 kHz. Waits for slow devices. Flag 0 = no answer</td><td>SCL 0, SDA 1 (pull-ups)</td></tr>
  </tbody>
</table>

All but `square_wave.asm` use the FIFOs, which are not on the chip yet. The tests play the FIFOs. I2C reading is not written yet.

To run two at once, give them different ports, pins, slots and programs. `uart_tx.asm` and `uart_rx.asm` already fit together.
