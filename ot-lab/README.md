# Ship and plant OT security lab

I wanted to know what a network monitor really sees on a ship and in a factory. So I built both as simulations, attacked them in seven ways and wrote down what was found and what wasn't. It all runs from packet captures on one Linux machine. No live equipment is involved.

[Jussi Fabre](https://jfabe.github.io/jussi-fabre-site/), OT/IT security architect with a master mariner degree.

## Networks

```mermaid
flowchart LR
  subgraph SHIP
    NAV["Navigation 10.10.10.0/24<br/>GPS, gyro, speed log<br/>IEC 61162-450 multicast"]
    MAC["Machinery 10.10.20.0/24<br/>ballast PLC, bilge PLC, monitoring<br/>Modbus TCP"]
    CREW["Crew 10.10.30.0/24"]
    RA["Remote access 10.10.40.0/24<br/>jump host"]
    RA -->|"tcp/502, read only"| MAC
    CREW -. "no conduit" .-> MAC
  end
  subgraph PLANT
    SUP["Supervision 10.20.10.0/24<br/>SCADA server"]
    CTL["Control 10.20.20.0/24<br/>drive PLC, pump PLC<br/>Modbus TCP"]
    OFF["Office 10.20.30.0/24"]
    SUP -->|"tcp/502"| CTL
    OFF -. "no conduit" .-> CTL
  end
```

Zones and allowed connections are in [`zones.json`](zones.json).

## Attacks and results

| # | What happens | Found by | IEC 62443-3-3 | ATT&CK for ICS |
|---|---|---|---|---|
| S1 | GNSS position is walked off course at 3 knots | `nav_check.py`, after 59 s | SR 3.5 input validation | T0856 Spoof Reporting Message |
| S2 | Unknown device publishes position as the GPS receiver | Suricata | SR 3.1 communication integrity | T0856 Spoof Reporting Message |
| S3 | Crew laptop opens four ballast valves | Suricata, zone check | SR 5.2 zone boundary protection | T0855 Unauthorized Command Message |
| S4 | Vendor session silences the bilge PLC (Force Listen Only) | Suricata | SR 2.1 authorization enforcement | T0814 Denial of Service |
| P1 | Office PC sweeps the controllers and asks for device identity | Suricata, zone check | SR 5.1 network segmentation | T0846 Remote System Discovery |
| P2 | Same PC stops a pump | Suricata, zone check | SR 5.2 zone boundary protection | T0855 Unauthorized Command Message |
| P3 | SCADA server sets motor speed to 2900 rpm, limit 1800 | Suricata | SR 3.5 input validation | T0836 Modify Parameter |

The captures also contain normal work: polling, valve commands, setpoint changes. None of that raises an alarm.

The ship part touches the segmentation, remote access and monitoring requirements in IACS UR E26. It is a lab, so don't read it as a compliance check.

Raw output: [`ship.txt`](results/ship.txt), [`plant.txt`](results/plant.txt), [`public_capture.txt`](results/public_capture.txt).

## Findings

### 1. A default setting hid 81 of 116 write commands

Generated traffic only proves so much, so I also ran the general rules on a [public Modbus capture](https://github.com/zeek/zeek/tree/master/testing/btest/Traces/modbus) from the Zeek project. One connection in it has 116 register writes. Suricata 7.0.3 reported 35.

The reason is `stream.reassembly.depth`. It is 1 MB by default, and after that Suricata stops looking at the connection. For web traffic that is usually fine. A SCADA server can keep the same connection to a PLC open for weeks, so nearly everything it writes goes past the monitor. With the depth at 0 (no limit) all 116 were reported.

If you monitor OT with Suricata, check this setting. Removing the limit costs memory.

### 2. Packet rules cannot see GNSS spoofing

In S1 every sentence is valid and comes from the right receiver, so there is nothing for a packet rule to catch. `nav_check.py` does what an officer does on the bridge: it compares the GNSS position with gyro heading and speed log. It looks at two minutes at a time and alarms when they differ by more than 1.5 knots. I ran each drift five times with different noise.

| Drift caused by the attacker | Time to alarm |
|---|---|
| 5 knots | 36 to 38 s |
| 3 knots | 56 to 59 s |
| 2 knots | 80 to 84 s |
| 1.5 knots | 104 to 110 s |
| 1 knot | not found |

There is a price for that limit. A real current of 1.6 knots gives a false alarm. A patient attacker who stays at 1 knot was not found in 20 minutes. On a real bridge, radar ranges and visual bearings are for that.

### 3. A zone model alone is not enough

S4 and P3 come through connections that are allowed, so the zone check says nothing. Only rules that read the Modbus function and value found them. The same goes for vendor access: calling it "read only" in a document doesn't help if the firewall simply opens port 502.

## What this lab doesn't show

- The ship and factory traffic is generated and simple. Real networks have more devices, more protocols and more noise.
- The public capture has another session that tries many Modbus function codes, six of them writes. My rules missed those six even without the depth limit. I haven't looked into why.
- It only detects. I haven't tested blocking, and I wouldn't put any of this inline on a control network as it is.
- The simulated ship holds a steady course. I haven't tested turns.

## Run it

Ubuntu 24.04:

```bash
sudo apt install suricata tshark
pip install -r requirements.txt     # in a virtual environment
./run.sh                 # build captures, run all checks
./public_capture.sh      # finding 1, downloads the Zeek capture
python3 -m pytest        # 9 tests
```

The captures in [`pcap/`](pcap/) open in Wireshark as they are.
