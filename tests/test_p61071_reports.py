import contextlib
import copy
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import extract_mfg_logs as app
from module import extract_p61071 as p61071


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="p61071_test_")
    try:
        yield tmp
    finally:
        shutil.rmtree(app.to_long_path(tmp), ignore_errors=True)


def _dict_to_xml_elements(tag_basetype, obj_dict):
    """Build an MSA XML <OBJECT> element tree matching a parsed dict."""
    obj_name = obj_dict.get("object-name", tag_basetype)
    lines = [f'  <OBJECT basetype="{tag_basetype}" name="{obj_name}">']
    nested = []
    for k, v in obj_dict.items():
        if k == "object-name":
            continue
        if isinstance(v, list):
            for child in v:
                nested.append((k, child))
        else:
            lines.append(f'    <PROPERTY name="{k}" type="string">{escape(str(v))}</PROPERTY>')
    for child_basetype, child_dict in nested:
        child_xml = _dict_to_xml_elements(child_basetype, child_dict)
        lines.extend("  " + row for row in child_xml.splitlines())
    lines.append("  </OBJECT>")
    return "\n".join(lines)


def _build_xml_response(request_cmd, payload_dict):
    """Build a complete <RESPONSE VERSION='L100' REQUEST='...'> XML block."""
    parts = [f'<RESPONSE VERSION="L100" REQUEST="{request_cmd}">']
    for basetype, items in payload_dict.items():
        for item in items:
            parts.append(_dict_to_xml_elements(basetype, item))
    parts.append("</RESPONSE>")
    return "\n".join(parts)


def _write_text(path_obj, text):
    """Write UTF-8 text safely across Windows MAX_PATH paths."""
    long_p = app.to_long_path(str(path_obj))
    os.makedirs(os.path.dirname(long_p), exist_ok=True)
    with open(long_p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _sample_p61071_payloads(
    sn_a="1VAD4YB00W",
    sn_b="1VAD4YB00Y",
    midplane_sn="1VAD4YB033",
    *,
    host_a="HPE00C0FF761C95A",
    host_b="HPE00C0FF761C95B",
    num_slots=24,
    all_disconnected=False,
):
    """Create consistent synthetic P61071-001 7-command payloads for iSCSI Controllers A & B."""
    status = lambda ts: [{
        "object-name": "status",
        "response-type": "Success",
        "response": f"Command completed successfully. ({ts})",
        "return-code": "0",
        "time-stamp": ts,
    }]

    fw_bundles = {
        "firmware-bundles": [{
            "object-name": "firmware-bundle",
            "bundle-version": "IN300R007",
            "build-date": "2025-07-30T16:48:42Z",
            "status": "Active",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
        }],
        "status": status("2026-09-30 13:10:01"),
    }

    sys_obj = {
        "object-name": "system-information",
        "system-name": "Uninitialized Name",
        "system-contact": "Uninitialized Contact",
        "system-location": "Uninitialized Location",
        "system-information": "Uninitialized Info",
        "midplane-serial-number": midplane_sn,
        "vendor-name": "HPE",
        "product-id": "MSA 2070 iSCSI",
        "product-brand": "MSA Storage",
        "scsi-vendor-id": "HPE",
        "scsi-product-id": "MSA 2070 iSCSI",
        "enclosure-count": "1",
        "health": "OK",
        "health-reason": "",
        "other-MC-status": "Operational",
        "pfuStatus": "Idle",
        "security-system-management": "Not in use",
        "supported-locales": "English (English), Japanese (日本語), Korean (한국어)",
        "redundancy": [{
            "object-name": "system-redundancy",
            "redundancy-mode": "Active-Active ULP",
            "redundancy-status": "Redundant",
            "controller-a-status": "Operational",
            "controller-a-serial-number": sn_a,
            "controller-b-status": "Operational",
            "controller-b-serial-number": sn_b,
        }],
    }

    system_cmd = {
        "system": [copy.deepcopy(sys_obj)],
        "status": status("2026-09-30 13:09:46"),
    }

    license_cmd = {
        "license": [{
            "object-name": "license",
            "license-key": "",
            "license-serial-number": "761C95",
            "platform-max-snapshots": "1024",
            "base-max-snapshots": "64",
            "max-snapshots": "64",
            "in-use-snapshots": "0",
            "max-snapshots-expiry": "Never",
            "virtualization": "Enabled",
            "virtualization-expiry": "Never",
            "performance-tier": "Disabled",
            "performance-tier-expiry": "Never",
            "volume-copy": "Enabled",
            "volume-copy-expiry": "Never",
            "remote-snapshot-replication": "Disabled",
            "remote-snapshot-replication-expiry": "Never",
            "vss": "Enabled",
            "vss-expiry": "Never",
        }],
        "status": status("2026-09-30 13:09:47"),
    }

    sku_list = [{
        "object-name": "sku",
        "sku-partnumber": "S1H47A",
        "sku_serialnumber": midplane_sn,
        "sku-revision": "2100",
        "enclosure-id": "1",
    }]

    fru_midplane = {
        "object-name": "enclosure-fru",
        "name": "CHASSIS_MIDPLANE",
        "description": "SPS-MSA 12G LFF Chassis",
        "part-number": "P62783-001",
        "serial-number": midplane_sn,
        "revision": "DL",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-02-04 01:12:00",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "MID-PLANE SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "enclosure-id": "1",
    }
    fru_a = {
        "object-name": "enclosure-fru",
        "name": "RAID_IOM",
        "description": "SPS-MSA 2070 iSCSI Controller",
        "part-number": "P61071-001",
        "serial-number": sn_a,
        "revision": "D",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-09-30 08:13:00",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "UPPER IOM SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "enclosure-id": "1",
    }
    fru_b = {
        "object-name": "enclosure-fru",
        "name": "RAID_IOM",
        "description": "SPS-MSA 2070 iSCSI Controller",
        "part-number": "P61071-001",
        "serial-number": sn_b,
        "revision": "D",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-09-30 08:13:00",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "LOWER IOM SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "enclosure-id": "1",
    }
    fru_psu_l = {
        "object-name": "enclosure-fru",
        "name": "POWER_SUPPLY",
        "description": "PWR SPLY,2U,ME4",
        "part-number": "DYJW5",
        "serial-number": "MY0DYJW5SGW005CQ000EA00",
        "revision": "A00",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "N/A",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "LEFT PSU SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "original-serialnumber": "PMF1104029P3QHP",
        "original-partnumber": "1104029-05",
        "original-revision": "",
        "enclosure-id": "1",
    }
    fru_psu_r = {
        "object-name": "enclosure-fru",
        "name": "POWER_SUPPLY",
        "description": "PWR SPLY,2U,ME4",
        "part-number": "DYJW5",
        "serial-number": "MY0DYJW5SGW005CQ000UA00",
        "revision": "A00",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "N/A",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "RIGHT PSU SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "original-serialnumber": "PMF1104029P3QKB",
        "original-partnumber": "1104029-05",
        "original-revision": "",
        "enclosure-id": "1",
    }
    fru_list = [fru_midplane, fru_a, fru_b, fru_psu_l, fru_psu_r]

    frus_cmd = {
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-09-30 13:10:01"),
    }

    secrets_cmd = {
        "enclosure-fru-secrets": [{
            "object-name": "fru-secrets",
            "fru-oui": "000E7F",
            "fru-revlevel": "2.1",
            "fru-supplierpn": "60-00000604-00-01",
            "fru-suppliersn": "BAKSZ2606761C95",
            "fru-tlapn": "S1H47A",
            "fru-tlasn": midplane_sn,
            "fru-oempn": "P62783-001",
            "fru-oemsn": midplane_sn,
            "fru-vendorid": "HPE",
            "fru-productid": "MSA 2070 iSCSI",
        }],
        "status": status("2026-09-30 13:10:02"),
    }

    def make_iscsi_port(cid, idx, mac_suffix):
        connected = not all_disconnected
        return {
            "object-name": "ports",
            "controller": cid,
            "port": f"{cid}{idx}",
            "media": "iSCSI",
            "target-id": "iqn.2015-11.com.hpe:storage.msa2070.baksz2606761c95",
            "status": "Up" if connected else "Disconnected",
            "actual-speed": "25Gb" if connected else "N/A",
            "configured-speed": "Auto",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
            "iscsi-port": [{
                "object-name": "port-details",
                "ip-version": "IPv4",
                "ip-address": "0.0.0.0",
                "gateway": "0.0.0.0",
                "netmask": "255.255.255.0",
                "mac-address": f"00:C0:FF:87:37:{mac_suffix}",
                "sfp-status": "OK" if connected else "Not present",
                "sfp-present": "Present" if connected else "Not present",
                "sfp-part-number": "SFP-25G-PC03" if connected else "",
                "sfp-10G-compliance": "N/A",
                "sfp-ethernet-compliance": "N/A",
                "sfp-cable-technology": "Passive" if connected else "N/A",
                "sfp-cable-length": "3" if connected else "0",
            }],
        }

    def make_ctrl(cid, sn, mac, ip, pos):
        return {
            "object-name": "controller",
            "controller-id": cid,
            "serial-number": sn,
            "hardware-version": "2.3",
            "cpld-version": "2.8",
            "mac-address": mac,
            "node-wwn": "208000C0FF761C95",
            "ip-address": ip,
            "ip-subnet-mask": "255.255.255.0",
            "ip-gateway": "10.0.0.254",
            "ip6-link-local-address": "fe80::1" if cid == "A" else "fe80::2",
            "ip6-link-local-gateway": "::",
            "autoconfig": "Enabled",
            "dhcpv6": "::",
            "slaac-ip": "::",
            "ip6-auto-gateway": "::",
            "disks": "0",
            "number-of-storage-pools": "0",
            "virtual-disks": "0",
            "system-memory-size": "24576",
            "host-ports": "4",
            "drive-channels": "4",
            "drive-bus-type": "SAS",
            "status": "Operational",
            "failed-over": "No",
            "fail-over-reason": "Not applicable",
            "multicore": "Enabled",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
            "position": pos,
            "phy-isolation": "Enabled",
            "redundancy-mode": "Active-Active ULP",
            "redundancy-status": "Redundant",
        }

    def make_versions(obj_name):
        return {
            "object-name": obj_name,
            "sc-cpu-type": "D-1627 2900MHz",
            "bundle-version": "IN300R007",
            "bundle-base-version": "I300",
            "build-date": "2025-07-30T16:48:42Z",
            "sc-fw": "INS300R25-01",
            "sc-baselevel": "INS300R25-01",
            "sc-fu-version": "1.76.1ddf7c1",
            "sc-loader": "0.019",
            "capi-version": "3.21",
            "mc-fw": "IXM300R025-01",
            "mc-loader": "1.76.1ddf7c1",
            "ec-fw": "6036",
            "pld-rev": "2.8",
            "hw-rev": "2.3",
            "him-rev": "2",
            "him-model": "4",
            "backplane-type": "7",
            "host-channel_revision": "2",
            "disk-channel_revision": "0",
            "mrc-version": "0.1.9.19",
            "ctk-version": "No CTK present",
            "mcos-version": "IPM300R025-01",
            "gem-version": "usm-rss_sbbsas_24g_loki_hpe-v6.x_lite-r2025.07.0_rc1_rel_57",
            "pubs-version": "",
            "translation-version": "8.3.0.10",
        }

    ports_a = [make_iscsi_port("A", i, f"7{i}") for i in range(1, 5)]
    ports_b = [make_iscsi_port("B", i, f"8{i}") for i in range(1, 5)]
    slots = [
        {
            "object-name": "drive",
            "status": "Not Present",
            "enclosure-id": "1",
            "slot": str(slot_num),
            "vendor": "N/A",
            "model": "N/A",
            "serial-number": "N/A",
            "size": "0B",
        }
        for slot_num in range(1, num_slots + 1)
    ]

    encl_model = "MSA2070-ENCL-LFF" if num_slots == 12 else "MSA2070-ENCL-SFF"
    midplane_type = "2U12-12Gv3" if num_slots == 12 else "2U24-12Gv3"

    # Put B before A intentionally to check canonical ordering
    config_cmd = {
        "system": [copy.deepcopy(sys_obj)],
        "controllers": [
            make_ctrl("B", sn_b, "00:C0:FF:83:62:C9", "10.0.0.3", "Bottom"),
            make_ctrl("A", sn_a, "00:C0:FF:83:62:E2", "10.0.0.2", "Top"),
        ],
        "dns-parameters": [
            {"object-name": "controller-b", "controller": "B", "name-servers": "10.0.0.254", "search-domains": ""},
            {"object-name": "controller-a", "controller": "A", "name-servers": "10.0.0.254", "search-domains": ""},
        ],
        "mgmt-hostnames": [
            {"object-name": "mgmt-hostnames", "controller": "B", "mgmt-hostname": host_b, "domain-name": ""},
            {"object-name": "mgmt-hostnames", "controller": "A", "mgmt-hostname": host_a, "domain-name": ""},
        ],
        "versions": [
            make_versions("controller-b-versions"),
            make_versions("controller-a-versions"),
        ],
        "fru-versions": [{
            "object-name": "fru-versions",
            "enclosure-id": "1",
            "midplane-versions": [{
                "object-name": "midplane-versions",
                "vpd-format-version": "13",
                "vpd-crc": "9B040A81",
                "cfg-mismatch-version": "00",
                "cpld-version": "2100",
                "fru-descriptor": "79",
                "part-number": "1110278-01",
                "midplane-serial-number": midplane_sn,
            }],
            "expander-versions": [
                {
                    "object-name": "expander-versions",
                    "name": "Root Expander-B",
                    "location": "Enclosure 1, Iom B",
                    "controller": "B",
                    "fw-revision": "6036",
                    "fw-revision-full": "06000036",
                    "vpd-format-version": "06",
                    "vpd-crc": "16DA015E",
                    "cfg-format-version": "01",
                    "cfg-crc": "B2FF3D7C",
                    "bootloader-version": "0100",
                    "cpld-version": "0208",
                    "part-number": "6005920202",
                    "serial-number": "BAFVN26338362C9",
                },
                {
                    "object-name": "expander-versions",
                    "name": "Root Expander-A",
                    "location": "Enclosure 1, Iom A",
                    "controller": "A",
                    "fw-revision": "6036",
                    "fw-revision-full": "06000036",
                    "vpd-format-version": "06",
                    "vpd-crc": "16DA015E",
                    "cfg-format-version": "01",
                    "cfg-crc": "B2FF3D7C",
                    "bootloader-version": "0100",
                    "cpld-version": "0208",
                    "part-number": "6005920202",
                    "serial-number": "BAFVN26338362E2",
                },
            ],
            "psu-versions": [
                {
                    "object-name": "psu-versions",
                    "name": "PSU 1, Left",
                    "fw-revision": "0303",
                    "dsp-version": "0202",
                    "vpd-format-version": "05",
                    "vpd-crc": "4D503DD4",
                    "fru-descriptor": "FD",
                    "part-number": "1104029-05",
                    "psu-serial-number": "PMF1104029P3QHP",
                },
                {
                    "object-name": "psu-versions",
                    "name": "PSU 2, Right",
                    "fw-revision": "0303",
                    "dsp-version": "0202",
                    "vpd-format-version": "05",
                    "vpd-crc": "4D503DD4",
                    "fru-descriptor": "FD",
                    "part-number": "1104029-05",
                    "psu-serial-number": "PMF1104029P3QKB",
                },
            ],
        }],
        "port": ports_b + ports_a,
        "drives": [],
        "enclosure-list": slots,
        "enclosures": [{
            "object-name": "enclosures",
            "enclosure-id": "1",
            "enclosure-wwn": "500C0FF0761C953C",
            "name": "",
            "location": "",
            "rack-number": "0",
            "rack-position": "0",
            "vendor": "HPE",
            "model": encl_model,
            "fru-tlapn": "S1H47A",
            "emp-a-ch-id-rev": "00:127 6036",
            "emp-b-ch-id-rev": "01:127 6036",
            "midplane-type": midplane_type,
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
            "midplane-serial-number": midplane_sn,
        }],
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-09-30 13:09:47"),
    }

    stale_certs = {
        "certificates": [{
            "object-name": "certinfo",
            "certificate-name": "gen_cert_a",
            "certificate-type": "Device-Cert",
            "certificate-controller": "A",
            "certificate-service-web": "x",
            "certificate-valid-from": "Jan  1 00:00:00 2020 GMT",
            "certificate-valid-till": "Jan  1 00:00:00 2030 GMT",
            "certificate-issued-to": "STALE_CERT",
            "certificate-issued-by": "STALE_CERT",
            "certificate-state": "Available",
            "certificate-status": "System-generated",
            "certificate-default-services": "WEB",
            "certificate-encryption-type": "RSA",
        }],
        "status": status("2026-01-01 00:00:00"),
    }

    fresh_certs = {
        "certificates": [
            {
                "object-name": "certinfo",
                "certificate-name": "gen_cert_b",
                "certificate-type": "Device-Cert",
                "certificate-controller": "B",
                "certificate-service-web": "x",
                "certificate-valid-from": "Sep 30 12:51:34 2026 GMT",
                "certificate-valid-till": "Sep 27 12:51:34 2036 GMT",
                "certificate-issued-to": host_b,
                "certificate-issued-by": host_b,
                "certificate-state": "Available",
                "certificate-status": "System-generated",
                "certificate-default-services": "WEB",
                "certificate-encryption-type": "RSA",
            },
            {
                "object-name": "certinfo",
                "certificate-name": "gen_cert_a",
                "certificate-type": "Device-Cert",
                "certificate-controller": "A",
                "certificate-service-web": "x",
                "certificate-valid-from": "Sep 30 12:53:27 2026 GMT",
                "certificate-valid-till": "Sep 27 12:53:27 2036 GMT",
                "certificate-issued-to": host_a,
                "certificate-issued-by": host_a,
                "certificate-state": "Available",
                "certificate-status": "System-generated",
                "certificate-default-services": "WEB",
                "certificate-encryption-type": "RSA",
            },
        ],
        "status": status("2026-09-30 13:01:40"),
    }

    return {
        "show firmware-bundles": fw_bundles,
        "show system": system_cmd,
        "show license": license_cmd,
        "show frus detail": frus_cmd,
        "show frus secrets": secrets_cmd,
        "show configuration": config_cmd,
        "stale_certs": stale_certs,
        "fresh_certs": fresh_certs,
    }


def _write_synthetic_p61071_unit(
    root_dir,
    payloads,
    *,
    folder_name="rbod_fin2_test_uut0_P61071-001_1VAD4YB00W_1VAD4YB00Y_20260930-133654",
    mfg_as_xml_only=False,
    xml_secrets_alias="show fru secrets",
):
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-09-30T13.37-b43d831"
    tr_dir = job_dir / "test-results"
    step58 = tr_dir / "58-_CTP_testcases_mfg-test_restore_default.py_RestoreDefault.test_restore_defaults_factory_remove_certs_-e630"
    step62 = tr_dir / "62-_CTP_testcases_mfg-test_rbod_test_mfg_default.py_Rbod_mfg_restore_default_test.test_mfg_restore_default_setting_-e630"

    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        "HOST_NAME: vnmctp116199\n"
        "SERIAL_NUMBER:\n"
        "- 1VAD4YB00W\n"
        "- 1VAD4YB00Y\n"
        "START_TIME: 2026-09-30 13:36:54.679598\n"
        "TEST_NAME: rbod_fin2_test\n"
        "TEST_STATUS: COMPLETED\n",
    )
    _write_text(
        job_dir / "results.json",
        '{"time": 7480.18, "pass": 56, "failures": 0, "errors": 0, "skip": 8, "total": 64}',
    )
    _write_text(
        job_dir / "job.log",
        "2026-09-30 13:35:53 INFO | Start\n"
        "2026-09-30 15:43:27 INFO | End\n"
        "Test Duration: 0 days 2 hours 7 minutes 34 seconds\n",
    )

    _write_text(
        step58 / "debug.log",
        _build_xml_response("show certificates", payloads["stale_certs"])
        + "\nnoise\n"
        + _build_xml_response("show certificates", payloads["fresh_certs"])
        + "\n",
    )

    mfg_chunks = []
    for cmd in p61071.P61071_MFG_COMMANDS:
        if mfg_as_xml_only:
            req_name = xml_secrets_alias if cmd == "show frus secrets" else cmd
            mfg_chunks.append(_build_xml_response(req_name, payloads[cmd]))
        else:
            mfg_chunks.append(f"2026-09-30 13:10:02|DEBUG   |MainThread  |avocado.test|rbod_test_mfg_default.py|0088|{cmd}: \n{repr(payloads[cmd])}\n")
    _write_text(step62 / "debug.log", "\n".join(mfg_chunks))

    return unit_dir, step58 / "debug.log", step62 / "debug.log"


class TestP61071Reports(unittest.TestCase):
    def test_p61071_detection_and_sn_extraction(self):
        self.assertTrue(p61071.check_is_p61071(part_number="P61071-001"))
        self.assertTrue(p61071.check_is_p61071("rbod_fin2_test_uut0_P61071-001_1VAD4YB00W_1VAD4YB00Y_20260930-133654"))
        self.assertFalse(p61071.check_is_p61071(part_number="P61070-001"))
        self.assertFalse(p61071.check_is_p61071(part_number="P71558-001"))
        self.assertFalse(p61071.check_is_p61071(part_number="S1H44-62001"))

        sns = app.detect_sns_from_folder(
            r"D:\logs\rbod_fin2_test_uut0_P61071-001_1VAD4YB00W_1VAD4YB00Y_20260930-133654"
        )
        self.assertEqual(sns, ["1VAD4YB00W", "1VAD4YB00Y"])

    def test_controller_detection_and_cross_checks(self):
        payloads = _sample_p61071_payloads()
        raw = {cmd: payloads[cmd] for cmd in p61071.P61071_MFG_COMMANDS}
        raw["show certificates"] = payloads["fresh_certs"]

        self.assertEqual(p61071.detect_p61071_controller(raw, "1vad4yb00w"), ("ctrla", "A"))
        self.assertEqual(p61071.detect_p61071_controller(raw, "1VAD4YB00Y"), ("ctrlb", "B"))

        with self.assertRaisesRegex(ValueError, "P61071-001:.*expected exactly 1 controller matching SN 'WRONG_SN'"):
            p61071.detect_p61071_controller(raw, "WRONG_SN")

        bad_loc = copy.deepcopy(raw)
        bad_loc["show configuration"]["enclosure-fru"][2]["fru-location"] = "UPPER IOM SLOT"
        with self.assertRaisesRegex(ValueError, "P61071-001:.*contradicts 'show configuration' FRU location"):
            p61071.detect_p61071_controller(bad_loc, "1VAD4YB00Y")

        bad_sys = copy.deepcopy(raw)
        bad_sys["show system"]["system"][0]["redundancy"][0]["controller-b-serial-number"] = "OTHER_B"
        with self.assertRaisesRegex(ValueError, "P61071-001:.*'show system' redundancy controller-b-serial-number"):
            p61071.detect_p61071_controller(bad_sys, "1VAD4YB00Y")

    def test_mfg_default_dict_and_xml_fallback_and_certs(self):
        payloads = _sample_p61071_payloads()
        with _long_temp_dir() as tmp_dict, _long_temp_dir() as tmp_xml:
            _, step58_log, dict_log = _write_synthetic_p61071_unit(tmp_dict, payloads, mfg_as_xml_only=False)
            _, _, xml_log = _write_synthetic_p61071_unit(tmp_xml, payloads, mfg_as_xml_only=True, xml_secrets_alias="show fru secrets")
            parsed_dict = p61071.parse_p61071_mfg_default_commands(str(dict_log))
            parsed_xml = p61071.parse_p61071_mfg_default_commands(str(xml_log))
            certs = p61071.parse_p61071_certificates(str(step58_log))

        for cmd in p61071.P61071_MFG_COMMANDS:
            self.assertEqual(parsed_xml[cmd]["status"][0]["response"], parsed_dict[cmd]["status"][0]["response"])
        self.assertEqual([c["certificate-name"] for c in certs["certificates"]], ["gen_cert_b", "gen_cert_a"])

    def test_seven_commands_iscsi_connected_and_12_slot_disconnected(self):
        payloads_24 = _sample_p61071_payloads(num_slots=24, all_disconnected=False)
        raw_24 = {cmd: payloads_24[cmd] for cmd in p61071.P61071_MFG_COMMANDS}
        raw_24["show certificates"] = payloads_24["fresh_certs"]

        prep_a, role_a, letter_a = p61071.prepare_p61071_data(raw_24, "1VAD4YB00W")
        prep_b, role_b, letter_b = p61071.prepare_p61071_data(raw_24, "1VAD4YB00Y")
        self.assertEqual((role_a, letter_a), ("ctrla", "A"))
        self.assertEqual((role_b, letter_b), ("ctrlb", "B"))

        cli_a = "".join(p61071.render_p61071_cli_report(prep_a, "1VAD4YB00W"))
        cli_b = "".join(p61071.render_p61071_cli_report(prep_b, "1VAD4YB00Y"))
        self.assertEqual(cli_a, cli_b)

        for expected in (
            "# show firmware-bundles",
            "# show system",
            "Product ID: MSA 2070 iSCSI",
            "# show license",
            "Licensing Serial Number: 761C95",
            "# show fru detail",
            "Part Number: P61071-001",
            "Serial Number: 1VAD4YB00W",
            "Serial Number: 1VAD4YB00Y",
            "# show fru secrets detail",
            "FRU ID Revision Level: 2.1",
            "SCSI Product ID: MSA 2070 iSCSI",
            "# show configuration",
            "Controller A Versions",
            "Controller B Versions",
            "Root Expander-A",
            "Root Expander-B",
            "PSU 1, Left",
            "PSU 2, Right",
            "iqn.2015-11.com.hpe:storage.msa2070.baksz2606761c95",
            "Port Details",
            "SFP-25G-PC03",
            "Cable Technology: Passive",
            "Cable Length: 3",
            "MSA2070-ENCL-SFF",
            "# show certificates",
            "gen_cert_a",
            "gen_cert_b",
        ):
            self.assertIn(expected, cli_b)
        self.assertEqual(cli_b.count("Port Details"), 8)
        self.assertEqual(cli_b.count("Not Present"), 24)
        self.assertNotIn("advanced-settings", cli_b)
        self.assertNotIn("STALE_CERT", cli_b)

        raw_b = "".join(p61071.render_p61071_raw_report(prep_b, "1VAD4YB00Y", letter_b))
        self.assertIn("# Raw MSA CLI Data — P61071-001", raw_b)
        self.assertIn("- **Target SN**: `1VAD4YB00Y`", raw_b)
        self.assertIn("- **Controller**: Controller B (`ctrlb`)", raw_b)
        self.assertIn("### Versions (Controller A vs Controller B)", raw_b)
        self.assertIn("### PSU Versions (PSU 1 vs PSU 2)", raw_b)

        # 12-slot disconnected layout (like FAIR Rev J PDF pages 4-13)
        payloads_12 = _sample_p61071_payloads(num_slots=12, all_disconnected=True)
        raw_12 = {cmd: payloads_12[cmd] for cmd in p61071.P61071_MFG_COMMANDS}
        raw_12["show certificates"] = payloads_12["fresh_certs"]
        prep_12, _, _ = p61071.prepare_p61071_data(raw_12, "1VAD4YB00Y")
        cli_12 = "".join(p61071.render_p61071_cli_report(prep_12, "1VAD4YB00Y"))
        self.assertEqual(cli_12.count("Not Present"), 12)
        self.assertIn("MSA2070-ENCL-LFF", cli_12)
        self.assertIn("2U12-12Gv3", cli_12)
        self.assertIn("SFP Status: Not present", cli_12)
        self.assertIn("Cable Length: 0", cli_12)

    def test_end_to_end_both_controllers_zip_batch_and_fail_before_write(self):
        payloads = _sample_p61071_payloads()

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_p61071_unit(tmp, payloads)
            out_dir = Path(tmp) / "out"

            res_b = app.process_single_extraction(str(unit_dir), "1VAD4YB00Y", str(out_dir), quiet=True)
            res_a = app.process_single_extraction(str(unit_dir), "1VAD4YB00W", str(out_dir), quiet=True)
            self.assertEqual(res_b["unit_type"], "IO P61071")
            self.assertEqual(res_b["controller"], "ctrlb")
            self.assertEqual(res_b["warnings"], [])
            self.assertEqual(res_a["unit_type"], "IO P61071")
            self.assertEqual(res_a["controller"], "ctrla")
            self.assertEqual(res_a["warnings"], [])

            fw_b = (out_dir / "P61071-001_1VAD4YB00Y" / "FW_1VAD4YB00Y.txt").read_bytes()
            raw_b = (out_dir / "P61071-001_1VAD4YB00Y" / "FW_RAW_1VAD4YB00Y.md").read_bytes()
            fw_a = (out_dir / "P61071-001_1VAD4YB00W" / "FW_1VAD4YB00W.txt").read_bytes()
            self.assertEqual(fw_a, fw_b)
            for raw_bytes in (fw_b, raw_b):
                self.assertIn(b"\r\n", raw_bytes)
                self.assertFalse(raw_bytes.endswith(b"\r\n"))

            zip_path = Path(tmp) / f"{unit_dir.name}.zip"
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                long_unit_root = app.to_long_path(str(unit_dir))
                for root, _, files in os.walk(long_unit_root):
                    for fname in files:
                        full_long = os.path.join(root, fname)
                        rel_path = os.path.relpath(app.from_long_path(full_long), str(unit_dir))
                        zf.write(full_long, arcname=os.path.join(unit_dir.name, rel_path))

            zip_out = Path(tmp) / "zip_out"
            res_zip = app.process_single_extraction(str(zip_path), "1VAD4YB00Y", str(zip_out), quiet=True)
            self.assertEqual(res_zip["controller"], "ctrlb")
            self.assertEqual((zip_out / "P61071-001_1VAD4YB00Y" / "FW_1VAD4YB00Y.txt").read_bytes(), fw_b)

            sample_dir = Path(tmp) / "sample_b"
            shutil.copytree(out_dir / "P61071-001_1VAD4YB00Y", sample_dir)
            matched, results = app.compare_with_golden_sample(str(out_dir / "P61071-001_1VAD4YB00Y"), str(sample_dir))
            self.assertTrue(matched)
            self.assertEqual(sorted(r["file"] for r in results), ["FW_1VAD4YB00Y.txt", "FW_RAW_1VAD4YB00Y.md"])

            batch_out = Path(tmp) / "batch_out"
            batch_results = app.run_batch_extraction(
                [(str(unit_dir), "", str(batch_out))],
                max_workers=1,
                export_csv=False,
            )
            self.assertEqual(len(batch_results), 1)
            self.assertEqual(batch_results[0]["sn"], "1VAD4YB00W")
            self.assertEqual(batch_results[0]["unit_type"], "IO P61071")
            self.assertEqual(batch_results[0]["controller"], "ctrla")
            self.assertEqual((batch_out / "P61071-001_1VAD4YB00W" / "FW_1VAD4YB00W.txt").read_bytes(), fw_a)

        with _long_temp_dir() as tmp_err:
            unit_dir, step58_log, _ = _write_synthetic_p61071_unit(tmp_err, payloads)
            out_dir = Path(tmp_err) / "out"
            _write_text(step58_log, "no cert xml\n")
            with self.assertRaisesRegex(ValueError, "P61071-001:.*show certificates"):
                app.process_single_extraction(str(unit_dir), "1VAD4YB00Y", str(out_dir), quiet=True)
            self.assertFalse((out_dir / "P61071-001_1VAD4YB00Y").exists())


if __name__ == "__main__":
    unittest.main()
