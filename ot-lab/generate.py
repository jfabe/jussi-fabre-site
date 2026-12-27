#!/usr/bin/env python3
"""Build the two lab captures. All traffic is synthetic; no real vessel or plant data."""
import math, random, struct, sys
from pathlib import Path
from scapy.all import Ether, IP, UDP, TCP, Raw, wrpcap

T0 = 1_760_000_000
KN = 1852 / 3600            # knots -> m/s
M_LAT = 111_120             # metres per degree of latitude
NAVD = ("239.192.0.4", 60004)   # IEC 61162-450 navigation data group


def nmea(body):
    c = 0
    for ch in body:
        c ^= ord(ch)
    return f"${body}*{c:02X}"


def dm(v, width):
    v = abs(v)
    return f"{int(v):0{width}d}{(v % 1) * 60:07.4f}"


def mac(ip):
    return "02:00:" + ":".join(f"{int(x):02x}" for x in ip.split("."))


def pkt(t, src, dst, l4, payload=b""):
    dmac = "01:00:5e:40:00:04" if dst.startswith("239.") else mac(dst)
    p = Ether(src=mac(src), dst=dmac) / IP(src=src, dst=dst) / l4
    if payload:
        p = p / Raw(payload)
    p.time = T0 + t
    return p


def nav(t, src, sfi, sentence, n):
    tag = f"s:{sfi},n:{n % 1000}"
    c = 0
    for ch in tag:
        c ^= ord(ch)
    data = b"UdPbC\0" + f"\\{tag}*{c:02X}\\{sentence}\r\n".encode()
    return pkt(t, src, NAVD[0], UDP(sport=60004, dport=NAVD[1]), data)


class Modbus:
    """One TCP connection. Requests are queued and written in time order by close() or done(),
    so sequence numbers stay correct whatever order the scenario adds them in."""

    def __init__(self, out, t, client, server, sport):
        self.o, self.c, self.s, self.sp = out, client, server, sport
        self.a, self.b, self.tid, self.q = 1000, 5000, 0, []
        self._c(t, "S"); self.a += 1
        self._s(t + .001, "SA"); self.b += 1
        self._c(t + .002, "A")

    def _c(self, t, f, d=b""):
        self.o.append(pkt(t, self.c, self.s, TCP(sport=self.sp, dport=502, flags=f, seq=self.a, ack=self.b if f != "S" else 0), d))

    def _s(self, t, f, d=b""):
        self.o.append(pkt(t, self.s, self.c, TCP(sport=502, dport=self.sp, flags=f, seq=self.b, ack=self.a), d))

    def ask(self, t, req, resp, unit=1):
        self.q.append((t, req, resp, unit))

    def done(self):
        for item in sorted(self.q, key=lambda i: i[0]):
            self._send(*item)
        self.q = []

    def _send(self, t, req, resp, unit):
        self.tid += 1
        h = lambda pdu: struct.pack(">HHHB", self.tid, 0, len(pdu) + 1, unit) + pdu
        q, r = h(req), h(resp)
        self._c(t, "PA", q); self.a += len(q)
        self._s(t + .004, "PA", r); self.b += len(r)
        self._c(t + .005, "A")

    def read(self, t, addr, values):
        self.ask(t, struct.pack(">BHH", 3, addr, len(values)),
                 struct.pack(">BB", 3, 2 * len(values)) + struct.pack(f">{len(values)}H", *values))

    def coil(self, t, addr, on):
        p = struct.pack(">BHH", 5, addr, 0xFF00 if on else 0)
        self.ask(t, p, p)

    def reg(self, t, addr, v):
        p = struct.pack(">BHH", 6, addr, v)
        self.ask(t, p, p)

    def close(self, t):
        self.done()
        self._c(t, "FA"); self.a += 1
        self._s(t + .001, "FA"); self.b += 1
        self._c(t + .002, "A")


def navigation(duration, drift_kn=0.0, drift_start=600, current_kn=0.4, seed=1):
    """Vessel steering 045 at 12 kn. From drift_start the GNSS position is walked off to starboard."""
    rnd, out = random.Random(seed), []
    lat0, lon0, hdg, stw = 59.90, 21.50, 45.0, 12.0
    n = e = off = 0.0
    for t in range(duration):
        h = hdg + rnd.gauss(0, .3)
        n += stw * KN * math.cos(math.radians(hdg))
        e += stw * KN * math.sin(math.radians(hdg)) + current_kn * KN
        if t >= drift_start:
            off += drift_kn * KN
        gn = n + off * math.cos(math.radians(hdg + 90)) + rnd.gauss(0, 1.5)
        ge = e + off * math.sin(math.radians(hdg + 90)) + rnd.gauss(0, 1.5)
        lat = lat0 + gn / M_LAT
        lon = lon0 + ge / (M_LAT * math.cos(math.radians(lat0)))
        hms = f"{t // 3600:02d}{t // 60 % 60:02d}{t % 60:02d}.00"
        pos = f"{dm(lat, 2)},N,{dm(lon, 3)},E"
        out += [nav(t, "10.10.10.11", "GP0001", nmea(f"GPGGA,{hms},{pos},1,10,0.9,20.0,M,18.0,M,,"), t),
                nav(t + .05, "10.10.10.13", "HE0001", nmea(f"HEHDT,{h % 360:.1f},T"), t),
                nav(t + .10, "10.10.10.14", "VD0001", nmea(f"VDVHW,,T,,M,{stw + rnd.gauss(0, .1):.1f},N,,K"), t)]
    return out


def ship(duration=1800):
    out = navigation(duration, drift_kn=3.0, drift_start=600)
    # Normal machinery traffic: alarm and monitoring system polls ballast and bilge PLCs.
    bal = Modbus(out, .2, "10.10.20.20", "10.10.20.10", 40001)
    bil = Modbus(out, .3, "10.10.20.20", "10.10.20.11", 40002)
    for t in range(1, duration, 2):
        bal.read(t + .2, 0, [620, 615, 0, 0]); bil.read(t + .3, 0, [120, 0])
    bal.coil(200.6, 3, True); bal.coil(380.6, 3, False)      # legitimate operator actions
    bal.done(); bil.done()
    # S2: unknown host publishes position as if it were the GPS receiver
    for k in range(30):
        out.append(nav(900.5 + k, "10.10.10.99", "GP0001",
                       nmea("GPGGA,001500.00,6000.0000,N,02200.0000,E,1,10,0.9,20.0,M,18.0,M,,"), k))
    # S3: laptop on the crew network opens ballast valves
    m = Modbus(out, 1100, "10.10.30.57", "10.10.20.10", 51515)
    for k in range(4):
        m.coil(1101 + k, k, True)
    m.close(1106)
    # Vendor service session through the jump host: reading is allowed ...
    v = Modbus(out, 1300, "10.10.40.5", "10.10.20.11", 52000)
    for k in range(10):
        v.read(1301 + k, 0, [120, 0])
    # S4: ... silencing the bilge PLC is not (FC 08 / 04, Force Listen Only Mode)
    v.ask(1320, struct.pack(">BHH", 8, 4, 0), struct.pack(">BHH", 8, 4, 0))
    v.close(1322)
    return out


def plant(duration=900):
    out = []
    a = Modbus(out, .2, "10.20.10.10", "10.20.20.10", 41001)
    b = Modbus(out, .3, "10.20.10.10", "10.20.20.11", 41002)
    for t in range(1, duration):
        a.read(t + .2, 0, [1450, 1480, 62]); b.read(t + .3, 0, [300, 41])
    a.reg(120.6, 10, 1400); a.reg(300.6, 10, 1500)           # normal setpoint changes, rpm
    # P1: office PC sweeps the controllers and asks for device identification
    for i in range(12):
        d = f"10.20.20.{10 + i}"
        if i < 2:
            s = Modbus(out, 400 + i, "10.20.30.44", d, 53000 + i)
            s.ask(400.3 + i, bytes([0x2B, 0x0E, 1, 0]), bytes([0x2B, 0x0E, 1, 1, 0, 0, 1, 0, 3]) + b"LAB")
            s.close(400.6 + i)
        else:
            out.append(pkt(400 + i, "10.20.30.44", d, TCP(sport=53000 + i, dport=502, flags="S", seq=1)))
    # P2: the same PC stops a pump
    m = Modbus(out, 500, "10.20.30.44", "10.20.20.11", 53100)
    m.coil(501, 0, False); m.close(502)
    # P3: allowed SCADA server, allowed function, dangerous value
    a.reg(700.6, 10, 2900)
    a.done(); b.done()
    return out


def save(name, packets):
    packets.sort(key=lambda p: p.time)
    wrpcap(str(name), packets)
    print(f"{name}: {len(packets)} packets")


if __name__ == "__main__":
    d = Path(sys.argv[1] if len(sys.argv) > 1 else "pcap")
    d.mkdir(exist_ok=True)
    save(d / "ship.pcap", ship())
    save(d / "plant.pcap", plant())
