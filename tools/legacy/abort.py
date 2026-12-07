import serial, time
s=serial.Serial('COM7',115200,timeout=0.1)
for _ in range(60):
    s.write(b'\x03'); time.sleep(0.05)
s.write(b'\r'); time.sleep(0.5)
buf=b''; t=time.time()
while time.time()-t<5:
    d=s.read(4096)
    if d: buf+=d
s.write(b'\r'); time.sleep(0.8)
buf+=s.read(8192)
s.close()
print(repr(buf[-400:]))
