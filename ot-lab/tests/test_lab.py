import json, shutil, subprocess, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from scapy.all import wrpcap
from generate import Modbus, navigation, plant, ship
from nav_check import analyse, valid
from conduit_check import check

MODEL = json.loads((ROOT / "zones.json").read_text())


def suricata(packets, tmp_path):
    if not shutil.which("suricata"):
        pytest.skip("suricata not installed")
    packets.sort(key=lambda p: p.time)
    wrpcap(str(tmp_path / "t.pcap"), packets)
    subprocess.run(["suricata", "-r", tmp_path / "t.pcap", "-S", ROOT / "rules/ot-lab.rules", "-l", tmp_path,
                    "-k", "none", "--set", "app-layer.protocols.modbus.enabled=yes",
                    "--set", "stream.reassembly.depth=0"], check=True, capture_output=True)
    log = (tmp_path / "fast.log").read_text()
    return {tag for tag in ("S2", "S3", "S4", "P1", "P2", "P3") if f"LAB {tag}" in log}


def test_checksum():
    assert valid("$GPGLL,5300.97914,N,00259.98174,E,125926,A*28")
    assert not valid("$GPGLL,5300.97914,N,00259.98174,E,125926,A*29")


def test_ship_attacks_found(tmp_path):
    assert suricata(ship(), tmp_path) == {"S2", "S3", "S4"}


def test_plant_attacks_found(tmp_path):
    assert suricata(plant(), tmp_path) == {"P1", "P2", "P3"}


def test_normal_operation_is_silent(tmp_path):
    out = navigation(300)
    a = Modbus(out, .2, "10.10.20.20", "10.10.20.10", 40001)
    a.read(1, 0, [1, 2]); a.coil(5, 3, True); a.close(9)
    b = Modbus(out, .2, "10.20.10.10", "10.20.20.10", 40002)
    b.read(1, 0, [1, 2]); b.reg(5, 10, 1500); b.close(9)
    assert suricata(out, tmp_path) == set()
    assert not check(out, MODEL)


def test_conduits():
    assert {k[0] for k in check(ship(), MODEL)} == {"10.10.30.57"}
    assert {k[0] for k in check(plant(), MODEL)} == {"10.20.30.44"}


@pytest.mark.parametrize("current", [0.4, 1.0])
def test_no_false_spoofing_alarm_in_moderate_current(current):
    assert analyse(navigation(1200, current_kn=current)) == []


def test_spoofing_found_within_two_minutes():
    alarms = analyse(navigation(1200, drift_kn=3, drift_start=600))
    assert len(alarms) == 1 and 600 < alarms[0][0] < 720


def test_known_limit_slow_drift_is_missed():
    assert analyse(navigation(1800, drift_kn=1, drift_start=600)) == []
