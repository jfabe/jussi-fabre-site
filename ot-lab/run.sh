#!/bin/bash
# Usage: ./run.sh            generate captures, run every check, write results/
set -euo pipefail
cd "$(dirname "$0")"
python3 generate.py pcap
for n in ship plant; do
  log=$(mktemp -d)
  suricata --runmode single -r pcap/$n.pcap -S rules/ot-lab.rules -l "$log" -k none \
    --set app-layer.protocols.modbus.enabled=yes \
    --set stream.reassembly.depth=0 >/dev/null 2>"$log/err" || { cat "$log/err"; exit 1; }
  { echo "== $n: Suricata =="; sed 's/  \[\*\*\] /  /; s/ \[\*\*\].*Priority: [0-9]*\]//' "$log/fast.log"
    echo "== $n: zones and conduits =="; python3 conduit_check.py pcap/$n.pcap
    if [ $n = ship ]; then echo "== $n: position plausibility =="; python3 nav_check.py pcap/$n.pcap; fi
  } | tee results/$n.txt
  rm -rf "$log"
done
