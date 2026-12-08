#!/usr/bin/env python3
"""Grab one frame from the HDMI capture card (Windows "USB Video") so the box's
screen can be checked without looking at it. Close the Windows Camera app first
- only one program can hold the device.

    python tools/grabframe.py                 # -> logs/screen_<time>.png
    python tools/grabframe.py --list          # show which camera index is which
"""
import argparse
import os
import sys
import time

import cv2

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))


def open_cam(idx):
    cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    return cap


def grab(cap, warm=15):
    frame = None
    for _ in range(warm):            # capture cards deliver stale/black frames first
        ok, f = cap.read()
        if ok:
            frame = f
        time.sleep(0.03)
    return frame


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--index', type=int, default=None, help='camera index (default: the 1080p-capable one)')
    p.add_argument('--list', action='store_true')
    p.add_argument('--out', default=None)
    a = p.parse_args()
    found = []
    for i in range(4):
        cap = open_cam(i)
        if cap is None:
            continue
        f = grab(cap, 5)
        h, w = (f.shape[:2] if f is not None else (0, 0))
        found.append((i, w, h))
        if a.list:
            print('index %d: %dx%d' % (i, w, h))
        cap.release()
    if a.list:
        return
    idx = a.index
    if idx is None:
        big = [i for i, w, h in found if w >= 1280]
        idx = big[0] if big else (found[0][0] if found else None)
    if idx is None:
        sys.exit('no camera device (is the Camera app holding it?)')
    cap = open_cam(idx)
    f = grab(cap)
    cap.release()
    if f is None:
        sys.exit('no frame from index %d' % idx)
    out = a.out or os.path.join(REPO, 'logs', 'screen_%s.png' % time.strftime('%H%M%S'))
    cv2.imwrite(out, f)
    mean = float(f.mean())
    print('%s  index=%d  %dx%d  mean=%.1f%s' % (out, idx, f.shape[1], f.shape[0], mean,
                                                '  (gáº§n nhÆ° Ä‘en)' if mean < 8 else ''))


if __name__ == '__main__':
    main()
