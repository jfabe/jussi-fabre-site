#!/usr/bin/env python3
"""List traffic between zones that no conduit in zones.json allows."""
import json, sys
from collections import Counter
from ipaddress import ip_address, ip_network
from pathlib import Path
from scapy.all import PcapReader, IP, TCP, UDP


def check(packets, model):
    nets = {z: ip_network(n) for z, n in model["zones"].items()}
    allowed = {(c["from"], c["to"], c["proto"], c["port"]) for c in model["conduits"]}
    zone = lambda ip: next((z for z, n in nets.items() if ip_address(ip) in n), "unknown")
    bad = Counter()
    for p in packets:
        if IP not in p or ip_address(p[IP].dst).is_multicast:
            continue
        if TCP in p:
            if p[TCP].flags != "S":      # connection attempts only
                continue
            proto, port = "tcp", p[TCP].dport
        elif UDP in p:
            proto, port = "udp", p[UDP].dport
        else:
            continue
        a, b = zone(p[IP].src), zone(p[IP].dst)
        if (a != b or a == "unknown") and (a, b, proto, port) not in allowed:
            bad[(p[IP].src, a, b, proto, port)] += 1
    return bad


if __name__ == "__main__":
    model = json.loads((Path(__file__).parent / "zones.json").read_text())
    found = check(PcapReader(sys.argv[1]), model)
    for (src, a, b, proto, port), n in found.items():
        print(f"VIOLATION {src} ({a}) -> {b} {proto}/{port}, {n} connection(s)")
    print(f"{len(found)} violation(s)")
