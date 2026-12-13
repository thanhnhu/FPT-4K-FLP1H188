#!/usr/bin/env python3
"""Log in on the box's UART (root/root bench image) and run shell commands.

    python tools/uartsh.py CMDFILE        # one command per line

Commands come from a file because `python` here is a pyenv-win .bat shim: cmd
eats `< > |` and newlines in arguments. Works where telnet does not (Debian).
Port: $FPTBOX_PORT, else COM6. Log: logs/uartsh.log
"""
import os
import sys
import time

import serial

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
s = serial.Serial(os.environ.get('FPTBOX_PORT', 'COM6'), 115200, timeout=0.2)
os.makedirs(os.path.join(REPO, 'logs'), exist_ok=True)
log = open(os.path.join(REPO, 'logs', 'uartsh.log'), 'a', encoding='latin1')

def until(marks, secs):
    buf, t0 = '', time.time()
    while time.time() - t0 < secs:
        d = s.read(4096).decode('latin1')
        if d:
            buf += d
            log.write(d); log.flush()
            if any(m in buf for m in marks):
                break
    return buf

def login():
    for _ in range(4):
        s.write(b'\x03'); time.sleep(0.5); s.write(b'\r')
        r = until(['login:', ':~# '], 8)
        if ':~# ' in r:
            return
        if 'login:' in r:
            s.write(b'root\r'); until(['Password:'], 10)
            s.write(b'root\r')
            if ':~# ' in until([':~# '], 20):
                return
    sys.exit('login failed')

def run(c, secs):
    s.write((c + '; echo __E""ND__$?\r').encode())
    r = until(['__END__'], secs)
    if '__END__' not in r:
        print(r[-3000:]); sys.exit('TIMEOUT: ' + c)
    return r.split('\n', 1)[-1].split('__END__')[0]

login()
run("stty cols 500; export PAGER=cat SYSTEMD_PAGER=cat", 10)
for c in [l for l in open(sys.argv[1]).read().splitlines() if l]:
    print('$ ' + c); print(run(c, 2100).replace('\r', ''), flush=True)
