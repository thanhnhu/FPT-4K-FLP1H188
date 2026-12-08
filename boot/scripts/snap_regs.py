"""One-off: snapshot CRG + perictrl in the miniboot state and in the fastboot
state (after its network init), to find what fastboot does to the internal
FEPHY that miniboot does not. Read-only."""
import json, re, sys, time
sys.path.insert(0, r'tools')
import emmctool as E
import fptbox as F

REGIONS = [(0xf8a22000, 0x400), (0xf8a20000, 0x400)]   # CRG, perictrl


def snap_mini(box):
    out = {}
    for base, ln in REGIONS:
        for off in range(0, ln, 0x40):
            r = box.cmd('md 0x%x 64' % (base + off), 0.6, maxw=5, prompt='miniboot#')
            for m in re.finditer(r'([0-9a-fA-F]{8}):((?: [0-9a-fA-F]{8}){1,4})', r):
                a = int(m.group(1), 16)
                for i, w in enumerate(m.group(2).split()):
                    out[a + 4 * i] = int(w, 16)
    return out


def snap_fast(box):
    out = {}
    for base, ln in REGIONS:
        r = box.cmd('md.l 0x%x 0x%x' % (base, ln // 4), 1.5, maxw=15)
        for m in re.finditer(r'([0-9a-fA-F]{8}):((?: [0-9a-fA-F]{8}){1,4})', r):
            a = int(m.group(1), 16)
            for i, w in enumerate(m.group(2).split()):
                out[a + 4 * i] = int(w, 16)
    return out


a = F.argparse.Namespace(port='COM6', log=r'logs\fptbox_uart.log', secs=90, auto=True,
                         server_ip='192.168.2.6')
F.sysrq_reboot(a)
assert F.run_em(E.do_catch, F.ns(a, secs=90)), 'no miniboot'
box = E.Box('COM6', 115200, a.log)
mini = snap_mini(box)
box.close()
print('miniboot words:', len(mini))
assert F.do_fastboot(a)
box = E.Box('COM6', 115200, a.log)
E.net_setup(box, F.BOX_IP, '192.168.2.6', '192.168.2.1', '255.255.255.0', '02:11:22:33:44:55', 1468)
fast = snap_fast(box)
box.close()
print('fastboot words:', len(fast))
diff = {hex(k): (hex(mini.get(k, -1)), hex(fast[k])) for k in sorted(fast) if mini.get(k) != fast[k]}
json.dump({'mini': {hex(k): hex(v) for k, v in mini.items()},
           'fast': {hex(k): hex(v) for k, v in fast.items()}, 'diff': diff},
          open(r'logs\crg_perictrl_mini_vs_fast.json', 'w'), indent=1)
for k, (m, f) in diff.items():
    print(k, 'mini', m, '-> fast', f)
