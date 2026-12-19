import contextlib
import copy
import csv
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import extract_mfg_logs as app
from module import extract_p61073 as p61073


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="p61073_test_")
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


def _sample_p61073_payloads(
    sn_a="1VAD4YB02B",
    sn_b="1VAD4YB01W",
    midplane_sn="CN0J2PTDSGW005BP0006A00",
    *,
    host_a="HPE00C0FF69B364A",
    host_b="HPE00C0FF69B364B",
    num_slots=24,
    all_disconnected=False,
):
    """Create consistent synthetic P61073-001 7-command payloads for SAS Controllers A & B."""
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
        "status": status("2026-09-29 09:56:00"),
    }

    sys_obj = {
        "object-name": "system-information",
        "system-name": "Uninitialized Name",
        "system-contact": "Uninitialized Contact",
        "system-location": "Uninitialized Location",
        "system-information": "Uninitialized Info",
        "midplane-serial-number": midplane_sn,
        "vendor-name": "HPE",
        "product-id": "MSA 2070 SAS",
        "product-brand": "MSA Storage",
        "scsi-vendor-id": "HPE",
        "scsi-product-id": "MSA 2070 SAS",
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
        "status": status("2026-09-29 09:56:35"),
    }

    license_cmd = {
        "license": [{
            "object-name": "license",
            "license-key": "",
            "license-serial-number": "69B364",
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
        "status": status("2026-09-29 09:56:36"),
    }

    sku_list = [{
        "object-name": "sku",
        "sku-partnumber": "1110280-01",
        "sku_serialnumber": midplane_sn,
        "sku-revision": "2100",
        "enclosure-id": "1",
    }]

    fru_midplane = {
        "object-name": "enclosure-fru",
        "name": "CHASSIS_MIDPLANE",
        "description": "ASSY,CHAS,RKMNT,2U24NPCM",
        "part-number": "J2PTD",
        "serial-number": midplane_sn,
        "revision": "A00",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2025-09-01 00:00:00",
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
        "description": "SPS-MSA 2070 SAS Controller",
        "part-number": "P61073-001",
        "serial-number": sn_a,
        "revision": "D",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-09-29 07:38:00",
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
        "description": "SPS-MSA 2070 SAS Controller",
        "part-number": "P61073-001",
        "serial-number": sn_b,
        "revision": "D",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-09-29 07:38:00",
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
        "serial-number": "MY0DYJW5SGW005CQ000CA00",
        "revision": "A00",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "N/A",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "LEFT PSU SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "original-serialnumber": "PMF1104029P3QK8",
        "original-partnumber": "1104029-05",
        "original-revision": "",
        "enclosure-id": "1",
    }
    fru_psu_r = {
        "object-name": "enclosure-fru",
        "name": "POWER_SUPPLY",
        "description": "PWR SPLY,2U,ME4",
        "part-number": "DYJW5",
        "serial-number": "MY0DYJW5SGW005CQ000MA00",
        "revision": "A00",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "N/A",
        "mfg-location": "",
        "mfg-vendor-id": "",
        "fru-location": "RIGHT PSU SLOT",
        "configuration-serialnumber": midplane_sn,
        "fru-status": "OK",
        "original-serialnumber": "PMF1104029P3QKY",
        "original-partnumber": "1104029-05",
        "original-revision": "",
        "enclosure-id": "1",
    }
    fru_list = [fru_midplane, fru_a, fru_b, fru_psu_l, fru_psu_r]

    frus_cmd = {
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-09-29 09:56:56"),
    }

    secrets_cmd = {
        "enclosure-fru-secrets": [{
            "object-name": "fru-secrets",
            "fru-oui": "000E7F",
            "fru-revlevel": "2.1",
            "fru-supplierpn": "60-00000604-00-01",
            "fru-suppliersn": "BAKSZ253869B364",
            "fru-tlapn": "P12941-001",
            "fru-tlasn": midplane_sn,
            "fru-oempn": "J2PTD",
            "fru-oemsn": midplane_sn,
            "fru-vendorid": "HPE",
            "fru-productid": "MSA 2070 SAS",
        }],
        "status": status("2026-09-29 09:56:57"),
    }

    def make_sas_port(cid, idx):
        connected = not all_disconnected
        port_offset = (idx - 1) if cid == "A" else (idx + 3)
        return {
            "object-name": "ports",
            "controller": cid,
            "port": f"{cid}{idx}",
            "media": "SAS",
            "target-id": f"500c0ff69b364{port_offset}00",
            "status": "Up" if connected else "Disconnected",
            "actual-speed": "12Gb" if connected else "Auto",
            "configured-speed": "",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
            "sas-port": [{
                "object-name": "port-details",
                "configured-topology": "Direct",
                "width": "4",
                "sas-lanes-expected": "4",
                "sas-active-lanes": "4" if connected else "0",
                "sas-disabled-lanes": "0",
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
            "node-wwn": "500C0FF69B364000",
            "ip-address": ip,
            "ip-subnet-mask": "255.255.255.0",
            "ip-gateway": "10.0.0.1",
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
            "him-rev": "1",
            "him-model": "15",
            "backplane-type": "7",
            "host-channel_revision": "0",
            "disk-channel_revision": "0",
            "mrc-version": "0.1.9.19",
            "ctk-version": "No CTK present",
            "mcos-version": "IPM300R025-01",
            "gem-version": "usm-rss_sbbsas_24g_loki_hpe-v6.x_lite-r2025.07.0_rc1_rel_57",
            "pubs-version": "1.0.0.16",
            "translation-version": "8.3.0.10",
        }

    ports_a = [make_sas_port("A", i) for i in range(1, 5)]
    ports_b = [make_sas_port("B", i) for i in range(1, 5)]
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

    # Put B before A intentionally to verify canonical A-before-B ordering
    config_cmd = {
        "system": [copy.deepcopy(sys_obj)],
        "controllers": [
            make_ctrl("B", sn_b, "00:C0:FF:69:B3:64", "10.0.0.3", "Bottom"),
            make_ctrl("A", sn_a, "00:C0:FF:69:B3:63", "10.0.0.2", "Top"),
        ],
        "dns-parameters": [
            {"object-name": "controller-b", "controller": "B", "name-servers": "", "search-domains": ""},
            {"object-name": "controller-a", "controller": "A", "name-servers": "", "search-domains": ""},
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
                "part-number": "1110280-01",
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
                    "serial-number": "BAFVN26338362D9",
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
                    "serial-number": "BAFVN26338362A2",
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
                    "psu-serial-number": "PMF1104029P3QK8",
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
                    "psu-serial-number": "PMF1104029P3QKY",
                },
            ],
        }],
        "port": ports_b + ports_a,
        "drives": [],
        "enclosure-list": slots,
        "enclosures": [{
            "object-name": "enclosures",
            "enclosure-id": "1",
            "enclosure-wwn": "500C0FF069B3643C",
            "name": "",
            "location": "",
            "rack-number": "0",
            "rack-position": "0",
            "vendor": "HPE",
            "model": encl_model,
            "fru-tlapn": "",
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
        "status": status("2026-09-29 09:56:58"),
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
                "certificate-valid-from": "Sep 29 09:38:27 2026 GMT",
                "certificate-valid-till": "Sep 26 09:38:27 2036 GMT",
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
                "certificate-valid-from": "Sep 29 09:40:29 2026 GMT",
                "certificate-valid-till": "Sep 26 09:40:29 2036 GMT",
                "certificate-issued-to": host_a,
                "certificate-issued-by": host_a,
                "certificate-state": "Available",
                "certificate-status": "System-generated",
                "certificate-default-services": "WEB",
                "certificate-encryption-type": "RSA",
            },
        ],
        "status": status("2026-09-29 09:49:28"),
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


def _write_synthetic_p61073_unit(
    root_dir,
    payloads,
    *,
    folder_name="rbod_fin2_test_uut0_P61073-001_1VAD4YB02B_1VAD4YB01W_20260929-150312",
    mfg_as_xml_only=False,
    xml_secrets_alias="show fru secrets",
):
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-09-29T15.03-92363c8"
    tr_dir = job_dir / "test-results"
    step58 = tr_dir / "58-_CTP_testcases_mfg-test_restore_default.py_RestoreDefault.test_restore_defaults_factory_remove_certs_-e630"
    step62 = tr_dir / "62-_CTP_testcases_mfg-test_rbod_test_mfg_default.py_Rbod_mfg_restore_default_test.test_mfg_restore_default_setting_-e630"

    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        "HOST_NAME: vnmctp116197\n"
        "SERIAL_NUMBER:\n"
        "- 1VAD4YB02B\n"
        "- 1VAD4YB01W\n"
        "START_TIME: 2026-09-29 15:03:12.679598\n"
        "TEST_NAME: rbod_fin2_test\n"
        "TEST_STATUS: COMPLETED\n",
    )
    _write_text(
        job_dir / "results.json",
        '{"time": 7400.5, "pass": 56, "failures": 0, "errors": 0, "skip": 8, "total": 64}',
    )
    _write_text(
        job_dir / "job.log",
        "2026-09-29 15:03:12 INFO | Start\n"
        "2026-09-29 17:10:00 INFO | End\n"
        "Test Duration: 0 days 2 hours 6 minutes 48 seconds\n",
    )

    _write_text(
        step58 / "debug.log",
        _build_xml_response("show certificates", payloads["stale_certs"])
        + "\nnoise\n"
        + _build_xml_response("show certificates", payloads["fresh_certs"])
        + "\n",
    )

    mfg_chunks = []
    for cmd in p61073.P61073_MFG_COMMANDS:
        if mfg_as_xml_only:
            req_name = xml_secrets_alias if cmd == "show frus secrets" else cmd
            mfg_chunks.append(_build_xml_response(req_name, payloads[cmd]))
        else:
            mfg_chunks.append(
                f"2026-09-29 09:56:58|DEBUG   |MainThread  |avocado.test|rbod_test_mfg_default.py|0088|{cmd}: \n{repr(payloads[cmd])}\n"
            )
    _write_text(step62 / "debug.log", "\n".join(mfg_chunks))

    return unit_dir, step58 / "debug.log", step62 / "debug.log"


class TestP61073Reports(unittest.TestCase):
    def test_p61073_detection_and_sn_extraction(self):
        self.assertTrue(p61073.check_is_p61073(part_number="P61073-001"))
        self.assertTrue(p61073.check_is_p61073("rbod_fin2_test_uut0_P61073-001_1VAD4YB02B_1VAD4YB01W_20260929-150312"))
        self.assertFalse(p61073.check_is_p61073(part_number="P61071-001"))
        self.assertFalse(p61073.check_is_p61073(part_number="P61070-001"))
        self.assertFalse(p61073.check_is_p61073(part_number="P71558-001"))
        self.assertFalse(p61073.check_is_p61073(part_number="S1H47-62001"))

        sns = app.detect_sns_from_folder(
            r"D:\logs\rbod_fin2_test_uut0_P61073-001_1VAD4YB02B_1VAD4YB01W_20260929-150312"
        )
        self.assertEqual(sns, ["1VAD4YB02B", "1VAD4YB01W"])

    def test_controller_detection_and_cross_checks(self):
        payloads = _sample_p61073_payloads()
        raw = {cmd: payloads[cmd] for cmd in p61073.P61073_MFG_COMMANDS}
        raw["show certificates"] = payloads["fresh_certs"]

        self.assertEqual(p61073.detect_p61073_controller(raw, "1vad4yb02b"), ("ctrla", "A"))
        self.assertEqual(p61073.detect_p61073_controller(raw, "1VAD4YB01W"), ("ctrlb", "B"))

        with self.assertRaisesRegex(ValueError, "P61073-001:.*expected exactly 1 controller matching SN 'WRONG_SN'"):
            p61073.detect_p61073_controller(raw, "WRONG_SN")

        bad_loc = copy.deepcopy(raw)
        bad_loc["show configuration"]["enclosure-fru"][2]["fru-location"] = "UPPER IOM SLOT"
        with self.assertRaisesRegex(ValueError, "P61073-001:.*contradicts 'show configuration' FRU location"):
            p61073.detect_p61073_controller(bad_loc, "1VAD4YB01W")

        bad_sys = copy.deepcopy(raw)
        bad_sys["show system"]["system"][0]["redundancy"][0]["controller-a-serial-number"] = "OTHER_A"
        with self.assertRaisesRegex(ValueError, "P61073-001:.*'show system' redundancy controller-a-serial-number"):
            p61073.detect_p61073_controller(bad_sys, "1VAD4YB02B")

    def test_mfg_default_dict_and_xml_fallback_and_certs(self):
        payloads = _sample_p61073_payloads()
        with _long_temp_dir() as tmp_dict, _long_temp_dir() as tmp_xml:
            _, step58_log, dict_log = _write_synthetic_p61073_unit(tmp_dict, payloads, mfg_as_xml_only=False)
            _, _, xml_log = _write_synthetic_p61073_unit(tmp_xml, payloads, mfg_as_xml_only=True, xml_secrets_alias="show fru secrets")
            parsed_dict = p61073.parse_p61073_mfg_default_commands(str(dict_log))
            parsed_xml = p61073.parse_p61073_mfg_default_commands(str(xml_log))
            certs = p61073.parse_p61073_certificates(str(step58_log))

        for cmd in p61073.P61073_MFG_COMMANDS:
            self.assertEqual(parsed_xml[cmd]["status"][0]["response"], parsed_dict[cmd]["status"][0]["response"])
        self.assertEqual([c["certificate-name"] for c in certs["certificates"]], ["gen_cert_b", "gen_cert_a"])

    def test_seven_commands_sas_connected_and_12_slot_disconnected(self):
        payloads_24 = _sample_p61073_payloads(num_slots=24, all_disconnected=False)
        raw_24 = {cmd: payloads_24[cmd] for cmd in p61073.P61073_MFG_COMMANDS}
        raw_24["show certificates"] = payloads_24["fresh_certs"]

        prep_a, role_a, letter_a = p61073.prepare_p61073_data(raw_24, "1VAD4YB02B")
        prep_b, role_b, letter_b = p61073.prepare_p61073_data(raw_24, "1VAD4YB01W")
        self.assertEqual((role_a, letter_a), ("ctrla", "A"))
        self.assertEqual((role_b, letter_b), ("ctrlb", "B"))

        cli_a = "".join(p61073.render_p61073_cli_report(prep_a, "1VAD4YB02B"))
        cli_b = "".join(p61073.render_p61073_cli_report(prep_b, "1VAD4YB01W"))
        self.assertEqual(cli_a, cli_b)

        for expected in (
            "# show firmware-bundles",
            "# show system",
            "Product ID: MSA 2070 SAS",
            "# show license",
            "Licensing Serial Number: 69B364",
            "# show fru detail",
            "Part Number: P61073-001",
            "Part Number: J2PTD",
            "Serial Number: 1VAD4YB02B",
            "Serial Number: 1VAD4YB01W",
            "# show fru secrets detail",
            "FRU ID Revision Level: 2.1",
            "SCSI Product ID: MSA 2070 SAS",
            "# show configuration",
            "Controller A Versions",
            "Controller B Versions",
            "Root Expander-A",
            "Root Expander-B",
            "PSU 1, Left",
            "PSU 2, Right",
            "Ports   Media   Target ID",
            "Topo(C)   Lanes Expected   Active Lanes   Disabled Lanes",
            "500c0ff69b364000",
            "Up        12Gb",
            "Direct    4                4              0",
            "MSA2070-ENCL-SFF",
            "# show certificates",
            "gen_cert_a",
            "gen_cert_b",
        ):
            self.assertIn(expected, cli_a)
        self.assertEqual(cli_a.count("Topo(C)   Lanes Expected   Active Lanes   Disabled Lanes"), 8)
        self.assertEqual(cli_a.count("Not Present"), 24)
        self.assertNotIn("advanced-settings", cli_a)
        self.assertNotIn("STALE_CERT", cli_a)

        raw_a = "".join(p61073.render_p61073_raw_report(prep_a, "1VAD4YB02B", letter_a))
        self.assertIn("# Raw MSA CLI Data — P61073-001", raw_a)
        self.assertIn("- **Target SN**: `1VAD4YB02B`", raw_a)
        self.assertIn("- **Unit Type**: Controller (`IO P61073` / HPE MSA 2070 SAS Controller)", raw_a)
        self.assertIn("- **Controller**: Controller A (`ctrla`)", raw_a)
        self.assertIn("### Versions (Controller A vs Controller B)", raw_a)
        self.assertIn("### PSU Versions (PSU 1 vs PSU 2)", raw_a)

        # 12-slot disconnected SAS layout (like FAIR Rev J PDF pages 4-12)
        payloads_12 = _sample_p61073_payloads(num_slots=12, all_disconnected=True)
        raw_12 = {cmd: payloads_12[cmd] for cmd in p61073.P61073_MFG_COMMANDS}
        raw_12["show certificates"] = payloads_12["fresh_certs"]
        prep_12, _, _ = p61073.prepare_p61073_data(raw_12, "1VAD4YB02B")
        cli_12 = "".join(p61073.render_p61073_cli_report(prep_12, "1VAD4YB02B"))
        self.assertEqual(cli_12.count("Not Present"), 12)
        self.assertIn("MSA2070-ENCL-LFF", cli_12)
        self.assertIn("2U12-12Gv3", cli_12)
        self.assertIn("Disconnected   Auto", cli_12)
        self.assertIn("Direct    4                0              0", cli_12)

    def test_end_to_end_both_controllers_zip_batch_cycle_time_and_fail_before_write(self):
        payloads = _sample_p61073_payloads()

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_p61073_unit(tmp, payloads)
            out_dir = Path(tmp) / "out"

            res_a = app.process_single_extraction(str(unit_dir), "1VAD4YB02B", str(out_dir), quiet=True)
            res_b = app.process_single_extraction(str(unit_dir), "1VAD4YB01W", str(out_dir), quiet=True)
            self.assertEqual(res_a["unit_type"], "IO P61073")
            self.assertEqual(res_a["controller"], "ctrla")
            self.assertEqual(res_a["warnings"], [])
            self.assertEqual(res_b["unit_type"], "IO P61073")
            self.assertEqual(res_b["controller"], "ctrlb")
            self.assertEqual(res_b["warnings"], [])

            fw_a = (out_dir / "P61073-001_1VAD4YB02B" / "FW_1VAD4YB02B.txt").read_bytes()
            raw_a = (out_dir / "P61073-001_1VAD4YB02B" / "FW_RAW_1VAD4YB02B.md").read_bytes()
            fw_b = (out_dir / "P61073-001_1VAD4YB01W" / "FW_1VAD4YB01W.txt").read_bytes()
            self.assertEqual(fw_a, fw_b)
            for raw_bytes in (fw_a, raw_a):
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
            res_zip = app.process_single_extraction(str(zip_path), "1VAD4YB02B", str(zip_out), quiet=True)
            self.assertEqual(res_zip["controller"], "ctrla")
            self.assertEqual((zip_out / "P61073-001_1VAD4YB02B" / "FW_1VAD4YB02B.txt").read_bytes(), fw_a)

            sample_dir = Path(tmp) / "sample_a"
            shutil.copytree(out_dir / "P61073-001_1VAD4YB02B", sample_dir)
            matched, results = app.compare_with_golden_sample(str(out_dir / "P61073-001_1VAD4YB02B"), str(sample_dir))
            self.assertTrue(matched)
            self.assertEqual(sorted(r["file"] for r in results), ["FW_1VAD4YB02B.txt", "FW_RAW_1VAD4YB02B.md"])

            (sample_dir / "FW_1VAD4YB02B.txt").write_text("tampered\n", encoding="utf-8")
            matched_bad, _ = app.compare_with_golden_sample(str(out_dir / "P61073-001_1VAD4YB02B"), str(sample_dir))
            self.assertFalse(matched_bad)

            batch_out = Path(tmp) / "batch_out"
            batch_results = app.run_batch_extraction(
                [(str(unit_dir), "", str(batch_out))],
                max_workers=1,
                export_csv=False,
            )
            self.assertEqual(len(batch_results), 1)
            self.assertEqual(batch_results[0]["sn"], "1VAD4YB02B")
            self.assertEqual(batch_results[0]["unit_type"], "IO P61073")
            self.assertEqual(batch_results[0]["controller"], "ctrla")
            self.assertEqual((batch_out / "P61073-001_1VAD4YB02B" / "FW_1VAD4YB02B.txt").read_bytes(), fw_a)

            ct_csv = Path(tmp) / "ct_out" / "Cycle_Time_Summary.csv"
            app.run_cycle_time_analysis([(str(unit_dir), "", str(ct_csv.parent))], output_csv_path=str(ct_csv))
            with open(ct_csv, "r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["Product_Family"], "IO P61073")
            self.assertEqual(rows[0]["Part_Number"], "P61073-001")

        with _long_temp_dir() as tmp_err:
            unit_dir, step58_log, _ = _write_synthetic_p61073_unit(tmp_err, payloads)
            out_dir = Path(tmp_err) / "out"
            _write_text(step58_log, "no cert xml\n")
            with self.assertRaisesRegex(ValueError, "P61073-001:.*show certificates"):
                app.process_single_extraction(str(unit_dir), "1VAD4YB02B", str(out_dir), quiet=True)
            self.assertFalse((out_dir / "P61073-001_1VAD4YB02B").exists())


if __name__ == "__main__":
    unittest.main()
