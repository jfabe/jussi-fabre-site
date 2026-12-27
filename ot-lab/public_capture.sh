#!/bin/bash
# Run the generic rules on a public Modbus capture from the Zeek project, with the default
# Suricata stream depth (1 MB) and with no limit, and compare with tshark's count of writes.
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
commit=13366d62d5eff903623ccc9bd00491f438098b85
curl -fsSL -o "$work/modbus.pcap" \
  "https://raw.githubusercontent.com/zeek/zeek/$commit/testing/btest/Traces/modbus/modbus.pcap"
echo "bb37b8992e8cefec6a6b4438656bb0f6dd6477e1a668905045a4cbe9d56ddc93  $work/modbus.pcap" | sha256sum -c --quiet
{
for depth in 1mb 0; do
  mkdir "$work/$depth"
  suricata -r "$work/modbus.pcap" -S rules/generic-modbus.rules -l "$work/$depth" -k none \
    --set app-layer.protocols.modbus.enabled=yes --set stream.reassembly.depth=$depth >/dev/null 2>&1
  echo "== Suricata, stream depth $depth =="
  grep -oE 'LAB [a-z ]+ \[\*\*.*' "$work/$depth/fast.log" \
    | sed -E 's/\[\*\*.*\} //; s/:[0-9]+ -> / -> /' | sort | uniq -c
done
echo "== tshark: write requests (FC 5, 6, 15, 16, 22, 23) =="
tshark -r "$work/modbus.pcap" -Y 'tcp.dstport==502 && modbus.func_code in {5,6,15,16,22,23}' \
  -T fields -e ip.src -e ip.dst 2>/dev/null | sort | uniq -c
} | tee results/public_capture.txt
