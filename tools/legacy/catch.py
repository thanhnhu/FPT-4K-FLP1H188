"""Flood Ctrl+C for N seconds to catch miniboot at power-up. Detect 'miniboot#'."""
import serial, time, sys
secs = float(sys.argv[1]) if len(sys.argv)>1 else 45
s = serial.Serial('COM7', 115200, timeout=0.02)
s.reset_input_buffer()
buf=b''; got=False; end=time.time()+secs
while time.time()<end:
    s.write(b'\x03')
    d=s.read(4096)
    if d: buf+=d
    if b'miniboot#' in buf[-300:]:
        got=True
        for _ in range(3): s.write(b'\r'); time.sleep(0.1); s.read(512)
        break
    time.sleep(0.02)
s.close()
sys.stdout.write(buf.decode('latin1')[-800:])
print('\n==MINIBOOT:', got)
