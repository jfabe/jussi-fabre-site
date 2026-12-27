#!/usr/bin/env python3
"""Compare GNSS movement with gyro heading and speed log.

A spoofed GNSS signal gives valid NMEA sentences from the right device, so packet rules
do not see it. The ship's own sensors do: over a time window the GNSS displacement has to
match heading x speed through water, within what current and leeway can explain.
"""
import argparse, math
from collections import deque
from scapy.all import PcapReader, UDP, IP

KN = 1852 / 3600


def valid(s):
    if not s.startswith("$") or "*" not in s:
        return False
    body, chk = s[1:].split("*", 1)
    c = 0
    for ch in body:
        c ^= ord(ch)
    try:
        return c == int(chk[:2], 16)
    except ValueError:
        return False


def sentences(packets, gps="10.10.10.11"):
    """Yield (time, fields). Position is taken only from the known GPS receiver."""
    for p in packets:
        if UDP not in p or not bytes(p[UDP].payload).startswith(b"UdPbC\0"):
            continue
        s = bytes(p[UDP].payload).decode("ascii", "replace").split("\\")[-1].strip()
        if valid(s) and not ("GGA" in s[:7] and p[IP].src != gps):
            yield float(p.time), s[1:].split("*")[0].split(",")


def deg(v, hemi):
    i = v.index(".") - 2
    d = int(v[:i]) + float(v[i:]) / 60
    return -d if hemi in "SW" else d


def analyse(packets, window=120, limit_kn=1.5, hold=10):
    """Return a list of alarms (start time, mismatch in knots)."""
    hdg = stw = start = None
    dn = de = 0.0
    last = None
    hist, alarms, over, active = deque(), [], 0, False
    for t, f in sentences(packets):
        start = start or t
        kind = f[0][2:]
        if kind == "HDT" and f[1]:
            hdg = math.radians(float(f[1]))
        elif kind == "VHW" and f[5]:
            stw = float(f[5]) * KN
        elif kind == "GGA" and f[2] and f[6] != "0":
            lat, lon = deg(f[2], f[3]), deg(f[4], f[5])
            if hdg is None or stw is None:
                continue
            if last is not None:
                dn += stw * math.cos(hdg) * (t - last)
                de += stw * math.sin(hdg) * (t - last)
            last = t
            hist.append((t, lat, lon, dn, de))
            while t - hist[0][0] > window:
                hist.popleft()
            t0, la0, lo0, n0, e0 = hist[0]
            if t - t0 < window - 2:
                continue
            gn = (lat - la0) * 111_120
            ge = (lon - lo0) * 111_120 * math.cos(math.radians(lat))
            miss = math.hypot(gn - (dn - n0), ge - (de - e0)) / (t - t0) / KN
            over = over + 1 if miss > limit_kn else 0
            if over >= hold and not active:
                alarms.append((round(t - start), round(miss, 2)))
                active = True
            elif miss < limit_kn * .7:
                active = False
    return alarms


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("pcap"); a.add_argument("--limit", type=float, default=1.5)
    a.add_argument("--window", type=int, default=120)
    o = a.parse_args()
    found = analyse(PcapReader(o.pcap), o.window, o.limit)
    for t, m in found:
        print(f"ALARM t={t}s GNSS disagrees with gyro and log by {m} kn")
    print(f"{len(found)} alarm(s)")
