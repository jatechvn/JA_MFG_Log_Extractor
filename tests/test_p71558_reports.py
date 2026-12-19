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
from module import extract_p71558 as p71558


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="p71558_test_")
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


def _sample_p71558_payloads(
    midplane_sn="CN0J2PTDSGW005BP0006A00",
    sku_sn="SAFVN262569B364",
    sn_a="1VAD4YB02J",
    sn_b="1VAD4YB02S",
    *,
    host_a="HPE00C0FF69B364A",
    host_b="HPE00C0FF69B364B",
):
    """Create consistent synthetic P71558-001 payloads (fixture chassis + dual controllers A/B)."""
    status = lambda ts: [{
        "object-name": "status",
        "response-type": "Success",
        "response": f"Command completed successfully. ({ts})",
        "return-code": "0",
        "time-stamp": ts,
    }]

    fw_bundles_cmd = {
        "firmware-bundles": [{
            "object-name": "firmware-bundle",
            "bundle-version": "IN300R007",
            "build-date": "2025-07-30T16:48:42Z",
            "status": "Active",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
        }],
        "status": status("2026-10-01 05:42:38"),
    }

    sys_obj = {
        "object-name": "system-information",
        "system-name": "Uninitialized Name",
        "system-contact": "Uninitialized Contact",
        "system-location": "Uninitialized Location",
        "system-information": "Uninitialized Info",
        "midplane-serial-number": midplane_sn,
        "vendor-name": "HPE",
        "product-id": "MSA 2070 FC",
        "product-brand": "MSA Storage",
        "scsi-vendor-id": "HPE",
        "scsi-product-id": "MSA 2070 FC",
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

    show_system_cmd = {
        "system": [copy.deepcopy(sys_obj)],
        "status": status("2026-10-01 05:42:23"),
    }

    show_license_cmd = {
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
        "status": status("2026-10-01 05:42:23"),
    }

    sku_list = [{
        "object-name": "sku",
        "sku-partnumber": "1110280-01",
        "sku_serialnumber": sku_sn,
        "sku-revision": "2100",
        "enclosure-id": "1",
    }]

    fru_list = [
        {
            "object-name": "enclosure-fru",
            "name": "CHASSIS_MIDPLANE",
            "description": "ASSY,CHAS,RKMNT,2U24NPCM",
            "part-number": "J2PTD",
            "serial-number": midplane_sn,
            "revision": "A00",
            "dash-level": "",
            "fru-shortname": "",
            "mfg-date": "2025-10-23 03:08:00",
            "mfg-location": "",
            "mfg-vendor-id": "",
            "fru-location": "MID-PLANE SLOT",
            "configuration-serialnumber": midplane_sn,
            "fru-status": "OK",
            "enclosure-id": "1",
        },
        {
            "object-name": "enclosure-fru",
            "name": "RAID_IOM",
            "description": "SPS-MSA 2070 32G FC Controller",
            "part-number": "P71558-001",
            "serial-number": sn_a,
            "revision": "C",
            "dash-level": "",
            "fru-shortname": "",
            "mfg-date": "2026-10-01 03:35:00",
            "mfg-location": "",
            "mfg-vendor-id": "",
            "fru-location": "UPPER IOM SLOT",
            "configuration-serialnumber": midplane_sn,
            "fru-status": "OK",
            "enclosure-id": "1",
        },
        {
            "object-name": "enclosure-fru",
            "name": "RAID_IOM",
            "description": "SPS-MSA 2070 32G FC Controller",
            "part-number": "P71558-001",
            "serial-number": sn_b,
            "revision": "C",
            "dash-level": "",
            "fru-shortname": "",
            "mfg-date": "2026-10-01 03:35:00",
            "mfg-location": "",
            "mfg-vendor-id": "",
            "fru-location": "LOWER IOM SLOT",
            "configuration-serialnumber": midplane_sn,
            "fru-status": "OK",
            "enclosure-id": "1",
        },
        {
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
        },
        {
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
        },
    ]

    show_frus_cmd = {
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-10-01 05:42:38"),
    }

    show_secrets_cmd = {
        "enclosure-fru-secrets": [{
            "object-name": "fru-secrets",
            "fru-oui": "000E7F",
            "fru-revlevel": "2.1",
            "fru-supplierpn": "1110471-02",
            "fru-suppliersn": "SGWUX254869B364",
            "fru-tlapn": "",
            "fru-tlasn": "",
            "fru-oempn": "J2PTD",
            "fru-oemsn": midplane_sn,
            "fru-vendorid": "HPE",
            "fru-productid": "MSA 2070 FC",
        }],
        "status": status("2026-10-01 05:42:39"),
    }

    def _make_ctrl(cid, serial, mac, ip_addr, pos):
        return {
            "object-name": "controller",
            "controller-id": cid,
            "serial-number": serial,
            "hardware-version": "2.3",
            "cpld-version": "2.7",
            "mac-address": mac,
            "node-wwn": "208000C0FF69B364",
            "ip-address": ip_addr,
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

    def _make_ver(obj_name):
        return {
            "object-name": obj_name,
            "sc-cpu-type": "D-1627 2900MHz",
            "bundle-version": "IN300R007",
            "bundle-base-version": "I300",
            "build-date": "2025-07-30T16:48:42Z",
            "sc-fw": "INS300R07-01",
            "sc-baselevel": "INS300R07-01",
            "sc-fu-version": "1.75.5fd39f6",
            "sc-loader": "0.019",
            "capi-version": "3.21",
            "mc-fw": "IXM300R007-01",
            "mc-loader": "1.75.5fd39f6",
            "ec-fw": "6036",
            "pld-rev": "2.7",
            "hw-rev": "2.3",
            "him-rev": "3",
            "him-model": "6",
            "backplane-type": "7",
            "host-channel_revision": "1",
            "disk-channel_revision": "0",
            "mrc-version": "0.1.9.19",
            "ctk-version": "No CTK present",
            "mcos-version": "IPM300R007-01",
            "gem-version": "usm-rss_sbbsas_24g_loki_hpe-v6.x_lite-r2025.07.0_rc1_rel_57",
            "pubs-version": "No Help Version",
            "translation-version": "8.3.0.5",
        }

    ports = []
    for cid, port_prefix, wwn_start in (("A", "A", 0x20), ("B", "B", 0x24)):
        for n in range(1, 5):
            ports.append({
                "object-name": "ports",
                "controller": cid,
                "port": f"{port_prefix}{n}",
                "media": "FC(P)",
                "target-id": f"{wwn_start + n - 1:02x}7000c0ff69b364",
                "status": "Up",
                "actual-speed": "32Gb",
                "configured-speed": "Auto",
                "health": "OK",
                "health-reason": "",
                "fc-port": [{
                    "object-name": "port-details",
                    "configured-topology": "PTP",
                    "primary-loop-id": "N/A",
                    "sfp-present": "Present",
                    "sfp-status": "OK",
                    "sfp-part-number": "FTLF8532P5BCV-1D",
                    "sfp-supported-speeds": "8G,16G,32G",
                }],
            })

    enclosure_slots = [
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
        for slot_num in range(1, 25)
    ]

    # Put B before A intentionally in raw payloads to test canonical ordering
    show_config_cmd = {
        "system": [copy.deepcopy(sys_obj)],
        "controllers": [
            _make_ctrl("B", sn_b, "00:C0:FF:83:62:D5", "10.0.0.3", "Bottom"),
            _make_ctrl("A", sn_a, "00:C0:FF:83:62:A1", "10.0.0.2", "Top"),
        ],
        "dns-parameters": [
            {"object-name": "ctrl-dns", "controller": "B", "name-servers": "10.0.0.254", "search-domains": ""},
            {"object-name": "ctrl-dns", "controller": "A", "name-servers": "10.0.0.254", "search-domains": ""},
        ],
        "mgmt-hostnames": [
            {"object-name": "mgmt-hostname", "controller": "B", "mgmt-hostname": host_b, "domain-name": ""},
            {"object-name": "mgmt-hostname", "controller": "A", "mgmt-hostname": host_a, "domain-name": ""},
        ],
        "versions": [
            _make_ver("controller-b-versions"),
            _make_ver("controller-a-versions"),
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
                    "vpd-crc": "3FD8BD59",
                    "cfg-format-version": "01",
                    "cfg-crc": "F530C1EC",
                    "bootloader-version": "0100",
                    "cpld-version": "0207",
                    "part-number": "6005920202",
                    "serial-number": "BAFVN26338362D5",
                },
                {
                    "object-name": "expander-versions",
                    "name": "Root Expander-A",
                    "location": "Enclosure 1, Iom A",
                    "controller": "A",
                    "fw-revision": "6036",
                    "fw-revision-full": "06000036",
                    "vpd-format-version": "06",
                    "vpd-crc": "3FD8BD59",
                    "cfg-format-version": "01",
                    "cfg-crc": "F530C1EC",
                    "bootloader-version": "0100",
                    "cpld-version": "0207",
                    "part-number": "6005920202",
                    "serial-number": "BAFVN26338362A1",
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
        "port": list(reversed(ports)),
        "drives": [],
        "enclosure-list": enclosure_slots,
        "enclosures": [{
            "object-name": "enclosures",
            "enclosure-id": "1",
            "enclosure-wwn": "500C0FF069B3643C",
            "name": "",
            "location": "",
            "rack-number": "0",
            "rack-position": "0",
            "vendor": "HPE",
            "model": "MSA2070-ENCL-SFF",
            "fru-tlapn": "",
            "emp-a-ch-id-rev": "00:127 6036",
            "emp-b-ch-id-rev": "01:127 6036",
            "midplane-type": "2U24-12Gv3",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
            "midplane-serial-number": midplane_sn,
        }],
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-10-01 05:42:24"),
    }

    stale_certs = {
        "certificates": [{
            "object-name": "certificate-status",
            "certificate-name": "gen_cert_a",
            "certificate-type": "Device-Cert",
            "certificate-controller": "A",
            "certificate-service-web": "x",
            "certificate-valid-from": "Jan  1 00:00:00 2020 GMT",
            "certificate-valid-till": "Jan  1 00:00:00 2030 GMT",
            "certificate-issued-to": host_a,
            "certificate-issued-by": host_a,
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
                "object-name": "certificate-status",
                "certificate-name": "gen_cert_b",
                "certificate-type": "Device-Cert",
                "certificate-controller": "B",
                "certificate-service-web": "x",
                "certificate-valid-from": "Oct  1 05:16:26 2026 GMT",
                "certificate-valid-till": "Sep 28 05:16:26 2036 GMT",
                "certificate-issued-to": host_b,
                "certificate-issued-by": host_b,
                "certificate-state": "Available",
                "certificate-status": "System-generated",
                "certificate-default-services": "WEB",
                "certificate-encryption-type": "RSA",
            },
            {
                "object-name": "certificate-status",
                "certificate-name": "gen_cert_a",
                "certificate-type": "Device-Cert",
                "certificate-controller": "A",
                "certificate-service-web": "x",
                "certificate-valid-from": "Oct  1 05:18:32 2026 GMT",
                "certificate-valid-till": "Sep 28 05:18:32 2036 GMT",
                "certificate-issued-to": host_a,
                "certificate-issued-by": host_a,
                "certificate-state": "Available",
                "certificate-status": "System-generated",
                "certificate-default-services": "WEB",
                "certificate-encryption-type": "RSA",
            },
        ],
        "status": status("2026-10-01 05:27:21"),
    }

    return {
        "show firmware-bundles": fw_bundles_cmd,
        "show system": show_system_cmd,
        "show license": show_license_cmd,
        "show frus detail": show_frus_cmd,
        "show frus secrets": show_secrets_cmd,
        "show configuration": show_config_cmd,
        "stale_certs": stale_certs,
        "fresh_certs": fresh_certs,
    }


def _write_synthetic_p71558_unit(
    root_dir,
    payloads,
    *,
    folder_name="rbod_fin2_test_uut0_P71558-001_1VAD4YB02J_1VAD4YB02S_20261001-104119",
    mfg_as_xml_only=False,
    xml_secrets_alias="show fru secrets",
):
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-10-01T10.42-01f7309"
    tr_dir = job_dir / "test-results"

    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        "HOST_NAME: vnmctp116197\n"
        "SERIAL_NUMBER:\n"
        "- 1VAD4YB02J\n"
        "- 1VAD4YB02S\n"
        "START_TIME: 2026-10-01 10:41:19.287046\n"
        "TEST_NAME: rbod_fin2_test\n"
        "TEST_STATUS: COMPLETED\n",
    )
    _write_text(
        job_dir / "results.json",
        '{"time_elapsed": 7699.22, "tests": [{"test": "1", "status": "PASS"}]}\n',
    )
    _write_text(
        job_dir / "job.log",
        "2026-10-01 10:40:21 INFO | Start\n"
        "2026-10-01 12:52:53 INFO | End\n"
        "Test Duration: 0 days 2 hours 12 minutes 32 seconds\n",
    )

    step58_log = tr_dir / "58-_CTP_testcases_mfg-test_restore_default.py_RestoreDefault.test_restore_defaults_factory_remove_certs_-e630" / "debug.log"
    _write_text(
        step58_log,
        _build_xml_response("show certificates", payloads["stale_certs"])
        + "\nnoise\n"
        + _build_xml_response("show certificates", payloads["fresh_certs"])
        + "\n",
    )

    step62_log = tr_dir / "62-_CTP_testcases_mfg-test_rbod_test_mfg_default.py_Rbod_mfg_restore_default_test.test_mfg_restore_default_setting_-e630" / "debug.log"
    chunks = []
    for cmd in p71558.P71558_MFG_COMMANDS:
        if mfg_as_xml_only:
            req_name = xml_secrets_alias if cmd == "show frus secrets" else cmd
            chunks.append(_build_xml_response(req_name, payloads[cmd]))
        else:
            chunks.append(f"2026-10-01 12:46:57|DEBUG   |MainThread  |avocado.test|rbod_test_mfg_default.py|0088|{cmd}: \n{repr(payloads[cmd])}\n")
    _write_text(step62_log, "\n".join(chunks))

    return unit_dir, step58_log, step62_log


class TestP71558Reports(unittest.TestCase):
    def test_p71558_detection_and_sn_extraction(self):
        self.assertTrue(p71558.check_is_p71558(part_number="P71558-001"))
        self.assertTrue(p71558.check_is_p71558("rbod_fin2_test_uut0_P71558-001_1VAD4YB02J_1VAD4YB02S_20261001-104119"))
        self.assertFalse(p71558.check_is_p71558(part_number="P61070-001"))
        self.assertFalse(p71558.check_is_p71558(part_number="S3T80-62001"))

        sns = app.detect_sns_from_folder(
            r"D:\logs\rbod_fin2_test_uut0_P71558-001_1VAD4YB02J_1VAD4YB02S_20261001-104119"
        )
        self.assertEqual(sns, ["1VAD4YB02J", "1VAD4YB02S"])

    def test_controller_detection_and_cross_checks(self):
        payloads = _sample_p71558_payloads()
        raw = {cmd: payloads[cmd] for cmd in p71558.P71558_MFG_COMMANDS}
        raw["show certificates"] = payloads["fresh_certs"]

        self.assertEqual(p71558.detect_p71558_controller(raw, "1vad4yb02j"), ("ctrla", "A"))
        self.assertEqual(p71558.detect_p71558_controller(raw, "1VAD4YB02S"), ("ctrlb", "B"))

        with self.assertRaisesRegex(ValueError, "P71558-001:.*expected exactly 1 controller matching SN 'WRONG_SN'"):
            p71558.detect_p71558_controller(raw, "WRONG_SN")

        bad_loc = copy.deepcopy(raw)
        bad_loc["show configuration"]["enclosure-fru"][1]["fru-location"] = "LOWER IOM SLOT"
        with self.assertRaisesRegex(ValueError, "P71558-001:.*contradicts 'show configuration' FRU location"):
            p71558.detect_p71558_controller(bad_loc, "1VAD4YB02J")

        bad_sys_red = copy.deepcopy(raw)
        bad_sys_red["show system"]["system"][0]["redundancy"][0]["controller-b-serial-number"] = "OTHER_CTRL_B"
        with self.assertRaisesRegex(ValueError, "P71558-001:.*'show system' redundancy controller-b-serial-number"):
            p71558.detect_p71558_controller(bad_sys_red, "1VAD4YB02S")

    def test_mfg_default_dict_and_xml_fallback_and_certs(self):
        payloads = _sample_p71558_payloads()
        with _long_temp_dir() as tmp_dict, _long_temp_dir() as tmp_xml:
            _, step58_log, dict_log = _write_synthetic_p71558_unit(tmp_dict, payloads, mfg_as_xml_only=False)
            _, _, xml_log = _write_synthetic_p71558_unit(tmp_xml, payloads, mfg_as_xml_only=True, xml_secrets_alias="show fru secrets")
            parsed_dict = p71558.parse_p71558_mfg_default_commands(str(dict_log))
            parsed_xml = p71558.parse_p71558_mfg_default_commands(str(xml_log))
            certs = p71558.parse_p71558_certificates(str(step58_log))

        for cmd in p71558.P71558_MFG_COMMANDS:
            self.assertEqual(parsed_xml[cmd]["status"][0]["response"], parsed_dict[cmd]["status"][0]["response"])
        self.assertEqual([c["certificate-name"] for c in certs["certificates"]], ["gen_cert_b", "gen_cert_a"])

    def test_seven_commands_and_raw_report_content(self):
        payloads = _sample_p71558_payloads()
        raw = {cmd: payloads[cmd] for cmd in p71558.P71558_MFG_COMMANDS}
        raw["show certificates"] = payloads["fresh_certs"]

        prep_a, role_a, letter_a = p71558.prepare_p71558_data(raw, "1VAD4YB02J")
        prep_b, role_b, letter_b = p71558.prepare_p71558_data(raw, "1VAD4YB02S")
        self.assertEqual((role_a, letter_a), ("ctrla", "A"))
        self.assertEqual((role_b, letter_b), ("ctrlb", "B"))

        cli_a = "".join(p71558.render_p71558_cli_report(prep_a, "1VAD4YB02J"))
        cli_b = "".join(p71558.render_p71558_cli_report(prep_b, "1VAD4YB02S"))
        self.assertEqual(cli_a, cli_b)

        for expected in (
            "# show firmware-bundles",
            "# show system",
            "Midplane Serial Number: CN0J2PTDSGW005BP0006A00",
            "# show license",
            "Licensing Serial Number: 69B364",
            "# show fru detail",
            "Part Number: J2PTD",
            "Part Number: P71558-001",
            "Serial Number: 1VAD4YB02J",
            "Serial Number: 1VAD4YB02S",
            "Original SN: PMF1104029P3QK8",
            "# show fru secrets detail",
            "FRU ID Revision Level: 2.1",
            "Top Level Assembly Part Number:",
            "Top Level Assembly Serial Number:",
            "OEM Part Number: J2PTD",
            "# show configuration",
            "Controller A Versions",
            "Controller B Versions",
            "Root Expander-A",
            "Root Expander-B",
            "PSU 1, Left",
            "PSU 2, Right",
            "2U24-12Gv3",
            "# show certificates",
            "gen_cert_a",
            "gen_cert_b",
            "Oct  1 05:18:32 2026 GMT",
            "Oct  1 05:16:26 2026 GMT",
        ):
            self.assertIn(expected, cli_b)
        self.assertEqual(cli_b.count("Not Present"), 24)
        self.assertNotIn("2020 GMT", cli_b)

        raw_a = "".join(p71558.render_p71558_raw_report(prep_a, "1VAD4YB02J", letter_a))
        raw_b = "".join(p71558.render_p71558_raw_report(prep_b, "1VAD4YB02S", letter_b))
        self.assertIn("- **Target SN**: `1VAD4YB02J`", raw_a)
        self.assertIn("- **Controller**: Controller A (`ctrla`)", raw_a)
        self.assertIn("- **Target SN**: `1VAD4YB02S`", raw_b)
        self.assertIn("- **Controller**: Controller B (`ctrlb`)", raw_b)
        self.assertIn("### Versions (Controller A vs Controller B)", raw_b)
        self.assertIn("### PSU Versions (PSU 1 vs PSU 2)", raw_b)

    def test_end_to_end_both_controllers_zip_and_batch_and_fail_before_write(self):
        payloads = _sample_p71558_payloads()

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_p71558_unit(tmp, payloads)
            out_dir = Path(tmp) / "out"

            res_b = app.process_single_extraction(str(unit_dir), "1VAD4YB02S", str(out_dir), quiet=True)
            res_a = app.process_single_extraction(str(unit_dir), "1VAD4YB02J", str(out_dir), quiet=True)
            self.assertEqual(res_b["unit_type"], "IO P71558")
            self.assertEqual(res_b["controller"], "ctrlb")
            self.assertEqual(res_b["warnings"], [])
            self.assertEqual(res_a["unit_type"], "IO P71558")
            self.assertEqual(res_a["controller"], "ctrla")
            self.assertEqual(res_a["warnings"], [])

            fw_b = (out_dir / "P71558-001_1VAD4YB02S" / "FW_1VAD4YB02S.txt").read_bytes()
            raw_b = (out_dir / "P71558-001_1VAD4YB02S" / "FW_RAW_1VAD4YB02S.md").read_bytes()
            fw_a = (out_dir / "P71558-001_1VAD4YB02J" / "FW_1VAD4YB02J.txt").read_bytes()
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
            res_zip = app.process_single_extraction(str(zip_path), "1VAD4YB02S", str(zip_out), quiet=True)
            self.assertEqual(res_zip["controller"], "ctrlb")
            self.assertEqual((zip_out / "P71558-001_1VAD4YB02S" / "FW_1VAD4YB02S.txt").read_bytes(), fw_b)

            batch_out = Path(tmp) / "batch_out"
            batch_results = app.run_batch_extraction(
                [(str(unit_dir), "", str(batch_out))],
                max_workers=1,
                export_csv=False,
            )
            self.assertEqual(len(batch_results), 1)
            self.assertEqual(batch_results[0]["sn"], "1VAD4YB02J")
            self.assertEqual(batch_results[0]["unit_type"], "IO P71558")
            self.assertEqual(batch_results[0]["controller"], "ctrla")
            self.assertEqual((batch_out / "P71558-001_1VAD4YB02J" / "FW_1VAD4YB02J.txt").read_bytes(), fw_a)

        with _long_temp_dir() as tmp_err:
            unit_dir, step58_log, _ = _write_synthetic_p71558_unit(tmp_err, payloads)
            out_dir = Path(tmp_err) / "out"
            _write_text(step58_log, "no cert xml\n")
            with self.assertRaisesRegex(ValueError, "show certificates"):
                app.process_single_extraction(str(unit_dir), "1VAD4YB02S", str(out_dir), quiet=True)
            self.assertFalse((out_dir / "P71558-001_1VAD4YB02S").exists())


if __name__ == "__main__":
    unittest.main()
