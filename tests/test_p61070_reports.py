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
from module import extract_p61070 as p61070


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="p61070_test_")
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


def _sample_p61070_payloads(
    sn_a="1VAD4YB005",
    sn_b="1VAD4YB00T",
    midplane_sn="1VAD4YB033",
    *,
    host_a="HPE00C0FF761C95A",
    host_b="HPE00C0FF761C95B",
    num_slots=24,
    all_disconnected=False,
):
    """Create consistent synthetic P61070-001 7-command payloads for Controllers A & B."""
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
            "bundle-version": "IN300R004",
            "build-date": "2024-09-22T12:00:30Z",
            "status": "Active",
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
        }],
        "status": status("2026-09-29 04:53:07"),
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
        "supported-locales": "English (English), Japanese (日本語), Korean (한국어), Chinese-Simplified (简体中文)",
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
        "status": status("2026-09-29 04:52:52"),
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
        "status": status("2026-09-29 04:52:53"),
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
        "description": "SPS-MSA 12G SFF Chassis",
        "part-number": "P62783-001",
        "serial-number": midplane_sn,
        "revision": "C",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-02-10 02:11:00",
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
        "description": "SPS-MSA 2070 16G FC Controller",
        "part-number": "P61070-001",
        "serial-number": sn_a,
        "revision": "C",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-09-28 00:54:00",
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
        "description": "SPS-MSA 2070 16G FC Controller",
        "part-number": "P61070-001",
        "serial-number": sn_b,
        "revision": "C",
        "dash-level": "",
        "fru-shortname": "",
        "mfg-date": "2026-09-28 00:55:00",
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
        "original-serialnumber": "PMF0992886G7LW0",
        "original-partnumber": "0992886-10",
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
        "original-serialnumber": "PMF0992886G7MXC",
        "original-partnumber": "0992886-10",
        "original-revision": "",
        "enclosure-id": "1",
    }
    fru_list = [fru_midplane, fru_a, fru_b, fru_psu_l, fru_psu_r]

    frus_cmd = {
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-09-29 04:53:07"),
    }

    secrets_cmd = {
        "enclosure-fru-secrets": [{
            "object-name": "fru-secrets",
            "fru-oui": "000E7F",
            "fru-revlevel": "2.1",
            "fru-supplierpn": "60-00000604-00-01",
            "fru-suppliersn": "BAKSZ2606761C95",
            "fru-tlapn": "",
            "fru-tlasn": "",
            "fru-oempn": "P62783-001",
            "fru-oemsn": midplane_sn,
            "fru-vendorid": "HPE",
            "fru-productid": "MSA 2070 FC",
        }],
        "status": status("2026-09-29 04:53:08"),
    }

    def make_port(cid, idx, wwn):
        connected = not all_disconnected
        return {
            "object-name": "ports",
            "controller": cid,
            "port": f"{cid}{idx}",
            "media": "FC(P)" if connected else "FC(-)",
            "target-id": wwn,
            "status": "Up" if connected else "Disconnected",
            "actual-speed": "16Gb" if connected else "N/A",
            "configured-speed": "Auto",
            "health": "OK",
            "health-reason": "",
            "fc-port": [{
                "object-name": "port-details",
                "configured-topology": "PTP",
                "primary-loop-id": "N/A",
                "sfp-status": "OK" if connected else "Not present",
                "sfp-present": "Present" if connected else "Not present",
                "sfp-part-number": "FTLF8529P4BCV-1D" if connected else "",
                "sfp-supported-speeds": "4G,8G,16G" if connected else "N/A",
            }],
        }

    def make_ctrl(cid, sn, mac, ip, pos):
        return {
            "object-name": "controller",
            "controller-id": cid,
            "serial-number": sn,
            "hardware-version": "2.3",
            "cpld-version": "2.7",
            "mac-address": mac,
            "node-wwn": "208000C0FF761C95",
            "ip-address": ip,
            "ip-subnet-mask": "255.255.0.0",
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
            "bundle-version": "IN300R004",
            "bundle-base-version": "I300",
            "build-date": "2024-09-22T12:00:30Z",
            "sc-fw": "INS300R04-01",
            "sc-baselevel": "INS300R04-01",
            "sc-fu-version": "1.76.1ddf7c1",
            "sc-loader": "0.019",
            "capi-version": "3.21",
            "mc-fw": "IXM300R004-01",
            "mc-loader": "1.76.1ddf7c1",
            "ec-fw": "6021",
            "pld-rev": "2.7",
            "hw-rev": "2.3",
            "him-rev": "3",
            "him-model": "2",
            "backplane-type": "7",
            "host-channel_revision": "1",
            "disk-channel_revision": "0",
            "mrc-version": "0.1.9.19",
            "ctk-version": "No CTK present",
            "mcos-version": "IPM300R004-01",
            "gem-version": "usm-rss_sbbsas_24g_loki_hpe-v6.x_lite-r2024.22.0_rc1_rel_5",
            "pubs-version": "",
            "translation-version": "8.3.0.5",
        }

    ports_a = [make_port("A", i, f"2{i-1}7000c0ff761c95") for i in range(1, 5)]
    ports_b = [make_port("B", i, f"2{i+3}7000c0ff761c95") for i in range(1, 5)]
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

    # Intentionally store B before A to verify canonical ordering
    config_cmd = {
        "system": [copy.deepcopy(sys_obj)],
        "controllers": [
            make_ctrl("B", sn_b, "00:C0:FF:FD:43:6C", "10.0.0.26", "Bottom"),
            make_ctrl("A", sn_a, "00:C0:FF:FD:44:5B", "10.0.0.15", "Top"),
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
                "vpd-crc": "54B4752D",
                "cfg-mismatch-version": "00",
                "cpld-version": "1600",
                "fru-descriptor": "81",
                "part-number": "1102234-02",
                "midplane-serial-number": midplane_sn,
            }],
            "expander-versions": [
                {
                    "object-name": "expander-versions",
                    "name": "Root Expander-B",
                    "location": "Enclosure 1, Iom B",
                    "controller": "B",
                    "fw-revision": "6021",
                    "fw-revision-full": "06000021",
                    "vpd-format-version": "06",
                    "vpd-crc": "16DA015E",
                    "cfg-format-version": "01",
                    "cfg-crc": "9D5CF78F",
                    "bootloader-version": "0100",
                    "cpld-version": "0207",
                    "part-number": "6005920202",
                    "serial-number": "BAKSZ2441FD436C",
                },
                {
                    "object-name": "expander-versions",
                    "name": "Root Expander-A",
                    "location": "Enclosure 1, Iom A",
                    "controller": "A",
                    "fw-revision": "6021",
                    "fw-revision-full": "06000021",
                    "vpd-format-version": "06",
                    "vpd-crc": "16DA015E",
                    "cfg-format-version": "01",
                    "cfg-crc": "9D5CF78F",
                    "bootloader-version": "0100",
                    "cpld-version": "0207",
                    "part-number": "6005920202",
                    "serial-number": "BAKSZ2441FD445B",
                },
            ],
            "psu-versions": [
                {
                    "object-name": "psu-versions",
                    "name": "PSU 1, Left",
                    "fw-revision": "033E",
                    "dsp-version": "030A",
                    "vpd-format-version": "05",
                    "vpd-crc": "3CFCE593",
                    "fru-descriptor": "FC",
                    "part-number": "0992886-10",
                    "psu-serial-number": "PMF0992886G7LW0",
                },
                {
                    "object-name": "psu-versions",
                    "name": "PSU 2, Right",
                    "fw-revision": "033E",
                    "dsp-version": "030A",
                    "vpd-format-version": "05",
                    "vpd-crc": "3CFCE593",
                    "fru-descriptor": "FC",
                    "part-number": "0992886-10",
                    "psu-serial-number": "PMF0992886G7MXC",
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
            "fru-tlapn": "",
            "emp-a-ch-id-rev": "00:127 6021",
            "emp-b-ch-id-rev": "01:127 6021",
            "midplane-type": midplane_type,
            "health": "OK",
            "health-reason": "",
            "health-recommendation": "",
            "midplane-serial-number": midplane_sn,
        }],
        "enclosure-sku": copy.deepcopy(sku_list),
        "enclosure-fru": copy.deepcopy(fru_list),
        "status": status("2026-09-29 04:52:53"),
    }

    stale_certs = {
        "certificates": [
            {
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
            },
        ],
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
                "certificate-valid-from": "Sep 29 04:24:31 2026 GMT",
                "certificate-valid-till": "Sep 26 04:24:31 2036 GMT",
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
                "certificate-valid-from": "Sep 29 04:26:28 2026 GMT",
                "certificate-valid-till": "Sep 26 04:26:28 2036 GMT",
                "certificate-issued-to": host_a,
                "certificate-issued-by": host_a,
                "certificate-state": "Available",
                "certificate-status": "System-generated",
                "certificate-default-services": "WEB",
                "certificate-encryption-type": "RSA",
            },
        ],
        "status": status("2026-09-29 04:36:39"),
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


def _write_synthetic_p61070_unit(
    root_dir,
    payloads,
    *,
    folder_name="rbod_fin2_test_uut0_P61070-001_1VAD4YB005_1VAD4YB00T_20260929-074944",
    mfg_as_xml_only=False,
    xml_secrets_alias="show fru secrets",
):
    """Create a synthetic CTP test directory for P61070-001."""
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-09-29T07.50-b43d831"
    tr_dir = job_dir / "test-results"
    step58 = tr_dir / "58-_CTP_testcases_mfg-test_restore_default.py_RestoreDefault.test_restore_defaults_factory_remove_certs_-e630"
    step62 = tr_dir / "62-_CTP_testcases_mfg-test_rbod_test_mfg_default.py_Rbod_mfg_restore_default_test.test_mfg_restore_default_setting_-e630"

    _write_text(
        unit_dir / f"{unit_dir.name}.log",
        "2026-09-29 07:49:44| DEBUG | rbod_fin2.py | 1163| Input Dict - {'uut_pn': 'P61070-001', 'employee_id': 'V1819130'}\n"
        "2026-09-29 07:48:56| SUM   | Local start time: 2026-09-29 07:48:56\n"
        "2026-09-29 09:58:33| SUM   | Script rbod_fin2_test passed\n"
        "2026-09-29 09:58:33| SUM   | Local end time: 2026-09-29 09:58:33\n"
        "2026-09-29 09:58:33| SUM   | Test duration: 0 days 2 hours 9 minutes 36 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        "HOST_NAME: vnmctp116199\n"
        "SERIAL_NUMBER:\n"
        "- 1VAD4YB005\n"
        "- 1VAD4YB00T\n"
        "START_TIME: 2026-09-29 07:49:44.971831\n"
        "TEST_NAME: rbod_fin2_test\n"
        "TEST_STATUS: COMPLETED\n",
    )
    _write_text(
        job_dir / "results.json",
        '{"time": 7613.49, "pass": 56, "failures": 0, "errors": 0, "skip": 8, "total": 64}',
    )

    cert_log_text = "\n\n".join([
        "2026-09-29 04:20:00|DEBUG|Bytes read:\n" + _build_xml_response("show certificates", payloads["stale_certs"]),
        "2026-09-29 04:36:39|DEBUG|Bytes read:\n" + _build_xml_response("show certificates", payloads["fresh_certs"]),
    ])
    _write_text(step58 / "debug.log", cert_log_text + "\n")

    mfg_chunks = []
    for cmd in p61070.P61070_MFG_COMMANDS:
        if mfg_as_xml_only:
            req_name = xml_secrets_alias if cmd == "show frus secrets" else cmd
            mfg_chunks.append(_build_xml_response(req_name, payloads[cmd]))
        else:
            mfg_chunks.append(f"2026-09-29 04:53:08|DEBUG   |MainThread  |avocado.test|rbod_test_mfg_default.py|0088|{cmd}:\n{repr(payloads[cmd])}")
    _write_text(step62 / "debug.log", "\n".join(mfg_chunks) + "\n")
    return unit_dir, step58 / "debug.log", step62 / "debug.log"


class P61070ReportsTest(unittest.TestCase):
    def test_package_pn_and_sn_detection_for_p61070_without_breaking_legacy(self):
        self.assertEqual(
            app.get_log_package_pn("rbod_fin2_test_uut0_P61070-001_1VAD4YB005_1VAD4YB00T_20260929-074944"),
            "P61070-001",
        )
        self.assertEqual(
            app.get_log_package_pn("rbod_fin2_test_uut0_P61070-001_1VAD4YB000_1VAD4YB007_20260928-155654"),
            "P61070-001",
        )
        self.assertEqual(
            app.get_log_package_pn("rbod_bft_test_uut0_BAFVN262583617D_20260716-100011"),
            "",
        )
        self.assertEqual(
            app.get_log_package_pn("jbod_cto_test_uut0_7PNTN_SGFVN26428364DE_20261024-074325"),
            "7PNTN",
        )

        self.assertTrue(p61070.check_is_p61070("rbod_fin2_test_uut0_P61070-001_1VAD4YB005_1VAD4YB00T_20260929-074944"))
        self.assertTrue(p61070.check_is_p61070("renamed_folder", "p61070-001"))
        self.assertFalse(p61070.check_is_p61070(part_number="P71558-001"))

        self.assertEqual(
            app.detect_sns_from_folder(r"D:\logs\rbod_fin2_test_uut0_P61070-001_1VAD4YB005_1VAD4YB00T_20260929-074944"),
            ["1VAD4YB005", "1VAD4YB00T"],
        )
        self.assertEqual(
            app.detect_sns_from_folder(r"D:\logs\rbod_fin2_test_uut0_P61070-001_1VAD4YB000_1VAD4YB007_20260928-155654.zip"),
            ["1VAD4YB000", "1VAD4YB007"],
        )

    def test_controller_matching_and_contradiction_rejection(self):
        payloads = _sample_p61070_payloads()
        raw = {cmd: payloads[cmd] for cmd in p61070.P61070_MFG_COMMANDS}
        raw["show certificates"] = payloads["fresh_certs"]

        self.assertEqual(
            p61070.detect_p61070_controller(raw["show configuration"], raw["show frus detail"], "1VAD4YB005"),
            ("ctrla", "A"),
        )
        self.assertEqual(
            p61070.detect_p61070_controller(raw["show configuration"], raw["show frus detail"], "1vad4yb00t"),
            ("ctrlb", "B"),
        )
        with self.assertRaisesRegex(ValueError, "expected exactly 1 controller matching SN"):
            p61070.detect_p61070_controller(raw["show configuration"], raw["show frus detail"], "UNKNOWN_SN")

        bad_frus = copy.deepcopy(raw["show frus detail"])
        bad_frus["enclosure-fru"][2]["fru-location"] = "UPPER IOM SLOT"
        with self.assertRaisesRegex(ValueError, "contradicts FRU location"):
            p61070.detect_p61070_controller(raw["show configuration"], bad_frus, "1VAD4YB00T")

        bad_sys = copy.deepcopy(raw)
        bad_sys["show system"]["system"][0]["redundancy"][0]["controller-b-serial-number"] = "1VAD4YB005"
        with self.assertRaisesRegex(ValueError, "'show system' redundancy controller-b-serial-number"):
            p61070.prepare_p61070_data(bad_sys, "1VAD4YB00T")

    def test_mfg_default_dict_and_xml_fallback_and_post_reset_certs(self):
        payloads = _sample_p61070_payloads()
        with _long_temp_dir() as tmp_dict, _long_temp_dir() as tmp_xml:
            _, step58_log, dict_log = _write_synthetic_p61070_unit(tmp_dict, payloads, mfg_as_xml_only=False)
            _, _, xml_log = _write_synthetic_p61070_unit(tmp_xml, payloads, mfg_as_xml_only=True, xml_secrets_alias="show fru secrets")
            parsed_dict = p61070.parse_p61070_mfg_default_commands(str(dict_log))
            parsed_xml = p61070.parse_p61070_mfg_default_commands(str(xml_log))
            certs = p61070.parse_p61070_certificates(str(step58_log))

        for cmd in p61070.P61070_MFG_COMMANDS:
            self.assertEqual(parsed_xml[cmd]["status"][0]["response"], parsed_dict[cmd]["status"][0]["response"])
        self.assertEqual([c["certificate-name"] for c in certs["certificates"]], ["gen_cert_b", "gen_cert_a"])

        raw = {**parsed_dict, "show certificates": certs}
        prep, role, letter = p61070.prepare_p61070_data(raw, "1VAD4YB005")
        self.assertEqual((role, letter), ("ctrla", "A"))
        ordered_certs = prep["show certificates"]["certificates"]
        self.assertEqual([c["certificate-controller"] for c in ordered_certs], ["A", "B"])

    def test_seven_commands_12_disconnected_and_24_connected_formats(self):
        # Test 24-slot connected 16Gb (like 1VAD4YB005/00T)
        payloads_24 = _sample_p61070_payloads(num_slots=24, all_disconnected=False)
        raw_24 = {cmd: payloads_24[cmd] for cmd in p61070.P61070_MFG_COMMANDS}
        raw_24["show certificates"] = payloads_24["fresh_certs"]

        prep_a, role_a, letter_a = p61070.prepare_p61070_data(raw_24, "1VAD4YB005")
        prep_b, role_b, letter_b = p61070.prepare_p61070_data(raw_24, "1VAD4YB00T")
        self.assertEqual((role_a, letter_a), ("ctrla", "A"))
        self.assertEqual((role_b, letter_b), ("ctrlb", "B"))

        cli_a = "".join(p61070.render_p61070_cli_report(prep_a, "1VAD4YB005", letter_a))
        cli_b = "".join(p61070.render_p61070_cli_report(prep_b, "1VAD4YB00T", letter_b))
        self.assertEqual(cli_a, cli_b)

        for expected in (
            "# show firmware-bundles",
            "# show system",
            "Midplane Serial Number: 1VAD4YB033",
            "# show license",
            "Licensing Serial Number: 761C95",
            "# show fru detail",
            "Part Number: P62783-001",
            "Part Number: P61070-001",
            "Serial Number: 1VAD4YB005",
            "Serial Number: 1VAD4YB00T",
            "Original SN: PMF0992886G7LW0",
            "# show fru secrets detail",
            "FRU ID Revision Level: 2.1",
            "# show configuration",
            "Controller A Versions",
            "Controller B Versions",
            "No Help Version",
            "Root Expander-A",
            "Root Expander-B",
            "PSU 1, Left",
            "PSU 2, Right",
            "16Gb",
            "FTLF8529P4BCV-1D",
            "MSA2070-ENCL-SFF",
            "2U24-12Gv3",
            "# show certificates",
            "gen_cert_a",
            "gen_cert_b",
            "Sep 29 04:26:28 2026 GMT",
            "Sep 29 04:24:31 2026 GMT",
        ):
            self.assertIn(expected, cli_a)
        self.assertEqual(cli_a.count("Not Present"), 24)
        self.assertNotIn("STALE_CERT", cli_a)
        self.assertNotIn("\nVersions\n--------", cli_a)

        gem_line = next(line for line in cli_a.splitlines() if line.startswith("GEM Version:"))
        gem_val = "usm-rss_sbbsas_24g_loki_hpe-v6.x_lite-r2024.22.0_rc1_rel_5"
        self.assertIn(f"{gem_val}    {gem_val}", gem_line)

        raw_a = "".join(p61070.render_p61070_raw_report(prep_a, "1VAD4YB005", letter_a))
        raw_b = "".join(p61070.render_p61070_raw_report(prep_b, "1VAD4YB00T", letter_b))
        self.assertIn("- **Target SN**: `1VAD4YB005`", raw_a)
        self.assertIn("- **Controller**: Controller A (`ctrla`)", raw_a)
        self.assertIn("- **Target SN**: `1VAD4YB00T`", raw_b)
        self.assertIn("- **Controller**: Controller B (`ctrlb`)", raw_b)
        self.assertIn("### Versions (Controller A vs Controller B)", raw_a)
        self.assertIn("### PSU Versions (PSU 1 vs PSU 2)", raw_a)

        # Test 12-slot disconnected format (like FAIR Rev J PDF pages 4-12)
        payloads_12 = _sample_p61070_payloads(num_slots=12, all_disconnected=True)
        raw_12 = {cmd: payloads_12[cmd] for cmd in p61070.P61070_MFG_COMMANDS}
        raw_12["show certificates"] = payloads_12["fresh_certs"]
        prep_12, _, _ = p61070.prepare_p61070_data(raw_12, "1VAD4YB005")
        cli_12 = "".join(p61070.render_p61070_cli_report(prep_12, "1VAD4YB005"))
        self.assertEqual(cli_12.count("Not Present"), 12)
        self.assertIn("MSA2070-ENCL-LFF", cli_12)
        self.assertIn("2U12-12Gv3", cli_12)
        a1_line = next(l for l in cli_12.splitlines() if l.startswith("A1 "))
        self.assertIn("Disconnected", a1_line)
        self.assertIn("Auto", a1_line)
        self.assertNotIn("N/A", a1_line)

    def test_fail_before_write_on_missing_required_sections(self):
        payloads = _sample_p61070_payloads()
        with _long_temp_dir() as tmp:
            unit_dir, step58_log, _ = _write_synthetic_p61070_unit(tmp, payloads)
            out_dir = Path(tmp) / "out"

            _write_text(step58_log, "no cert output here\n")
            with self.assertRaisesRegex(ValueError, "show certificates"):
                app.process_single_extraction(str(unit_dir), "1VAD4YB005", str(out_dir), quiet=True)
            self.assertFalse((out_dir / "P61070-001_1VAD4YB005").exists())

        bad_raw = _sample_p61070_payloads()
        bad_raw["show certificates"] = bad_raw["fresh_certs"]
        bad_raw["show configuration"]["port"] = [
            p for p in bad_raw["show configuration"]["port"] if p["controller"] != "B"
        ]
        with self.assertRaisesRegex(ValueError, "missing ports for Controller A or B"):
            p61070.prepare_p61070_data(bad_raw, "1VAD4YB00T")

        bad_raw2 = _sample_p61070_payloads()
        bad_raw2["show certificates"] = bad_raw2["fresh_certs"]
        bad_raw2["show configuration"]["fru-versions"][0]["expander-versions"] = [
            e for e in bad_raw2["show configuration"]["fru-versions"][0]["expander-versions"] if e["controller"] != "B"
        ]
        with self.assertRaisesRegex(ValueError, "missing expander-versions for Controller A or B"):
            p61070.prepare_p61070_data(bad_raw2, "1VAD4YB00T")

    def test_end_to_end_process_single_extraction_zip_and_golden_compare(self):
        payloads = _sample_p61070_payloads()
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_p61070_unit(tmp, payloads)
            out_dir = Path(tmp) / "out"

            res_a = app.process_single_extraction(str(unit_dir), "1VAD4YB005", str(out_dir), quiet=True)
            res_b = app.process_single_extraction(str(unit_dir), "1VAD4YB00T", str(out_dir), quiet=True)

            self.assertEqual(res_a["unit_type"], "IO P61070")
            self.assertEqual(res_a["controller"], "ctrla")
            self.assertEqual(res_a["warnings"], [])
            self.assertEqual(res_b["unit_type"], "IO P61070")
            self.assertEqual(res_b["controller"], "ctrlb")
            self.assertEqual(res_b["warnings"], [])

            fw_a_bytes = (out_dir / "P61070-001_1VAD4YB005" / "FW_1VAD4YB005.txt").read_bytes()
            fw_b_bytes = (out_dir / "P61070-001_1VAD4YB00T" / "FW_1VAD4YB00T.txt").read_bytes()
            raw_a_bytes = (out_dir / "P61070-001_1VAD4YB005" / "FW_RAW_1VAD4YB005.md").read_bytes()
            self.assertEqual(fw_a_bytes, fw_b_bytes)
            for raw_b in (fw_a_bytes, raw_a_bytes):
                self.assertIn(b"\r\n", raw_b)
                self.assertFalse(raw_b.endswith(b"\r\n"))

            zip_path = Path(tmp) / f"{unit_dir.name}.zip"
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                long_unit_root = app.to_long_path(str(unit_dir))
                for root, _, files in os.walk(long_unit_root):
                    for fname in files:
                        full_long = os.path.join(root, fname)
                        rel_path = os.path.relpath(app.from_long_path(full_long), str(unit_dir))
                        zf.write(full_long, arcname=os.path.join(unit_dir.name, rel_path))

            zip_out = Path(tmp) / "zip_out"
            res_zip = app.process_single_extraction(str(zip_path), "1VAD4YB005", str(zip_out), quiet=True)
            self.assertEqual(res_zip["controller"], "ctrla")
            self.assertEqual((zip_out / "P61070-001_1VAD4YB005" / "FW_1VAD4YB005.txt").read_bytes(), fw_a_bytes)

            sample_dir = Path(tmp) / "sample_a"
            shutil.copytree(out_dir / "P61070-001_1VAD4YB005", sample_dir)
            matched, results = app.compare_with_golden_sample(str(out_dir / "P61070-001_1VAD4YB005"), str(sample_dir))
            self.assertTrue(matched)
            self.assertEqual(sorted(r["file"] for r in results), ["FW_1VAD4YB005.txt", "FW_RAW_1VAD4YB005.md"])

            (sample_dir / "FW_RAW_1VAD4YB005.md").write_text("tampered\n", encoding="utf-8")
            matched_after, _ = app.compare_with_golden_sample(str(out_dir / "P61070-001_1VAD4YB005"), str(sample_dir))
            self.assertFalse(matched_after)


if __name__ == "__main__":
    unittest.main()
