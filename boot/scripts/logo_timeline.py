"""One-off: let the box autoboot the stock ROM while grabbing HDMI frames, to
see at which stage (miniboot or the stock kernel) the logo appears. Observe
only. UART transcript goes to logs/fptbox_uart.log (live monitor window)."""
import sys
import threading
import time

sys.path.insert(0, r'tools')
import cv2
import emmctool as E

LOG = r'logs\fptbox_uart.log'
marks = []           # (t, mean brightness)
stop = False


def grabber(t0):
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    n = 0
    while not stop:
        ok, f = cap.read()
        if ok:
            t = time.time() - t0
            m = float(f.mean())
            if not marks or abs(m - marks[-1][1]) > 2 or t - marks[-1][0] > 3:
                marks.append((t, m))
                if m > 8 and n < 6:
                    cv2.imwrite(r'logs\screen_autoboot_%02d.png' % n, f)
                    n += 1
        time.sleep(0.2)
    cap.release()


box = E.Box('COM6', 115200, LOG)
t0 = time.time()
th = threading.Thread(target=grabber, args=(t0,), daemon=True)
th.start()
time.sleep(3)
box.s.write(b'reset\r')
events = []
buf = ''
end = time.time() + 80
keys = ('miniboot 1.0', 'Press Ctrl+C', 'Secure OS', 'Starting kernel', 'Booting Linux',
        'Freeing unused', 'login:', 'hifb', 'logo', 'HDMI', 'hdmi', 'disp')
while time.time() < end:
    d = box.s.read(4096)
    if d:
        t = d.decode('latin1', 'replace')
        buf += t
        E.log(LOG, t)
        for line in t.splitlines():
            if any(k in line for k in keys):
                events.append((round(time.time() - t0, 1), line.strip()[:100]))
    if 'login:' in buf[-200:]:
        time.sleep(5)
        break
stop = True
th.join(3)
box.close()
print('UART events:')
for e in events[:50]:
    print('  %6.1fs  %s' % e)
print('screen brightness over time:')
for t, m in marks:
    print('  %6.1fs  mean=%.1f' % (t, m))
