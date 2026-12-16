import contextlib
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import extract_mfg_logs as app
from module import extract_chassis_5u as chassis_5u


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="f8jvr_test_")
    try:
        yield tmp
    finally:
        shutil.rmtree(app.to_long_path(tmp), ignore_errors=True)


def _write_text(path_obj, text):
    long_p = app.to_long_path(str(path_obj))
    os.makedirs(os.path.dirname(long_p), exist_ok=True)
    with open(long_p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _hex_row(offset, byte_val=0x41):
    bs = bytes([(byte_val + offset // 16 + i) & 0xFF for i in range(16)])
    hex_str = " ".join(f"{b:02x}" for b in bs)
    asc = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in bs)
    return f"{offset:04x}: {hex_str}  {asc}", f"{offset:04x}: {hex_str}"


def _sample_f8jvr_s07_lines(target_sn="SGFVN26468364CA", wwn="500c0ff08364ca3c", use_3678=True):
    check_code = "3678" if use_3678 else "3673"
    hdr_code = "3898" if use_3678 else "3893"
    sub_code = "3899" if use_3678 else "3894"
    rule_code = "3900" if use_3678 else "3895"
    name_code = "3908" if use_3678 else "3903"
    val_code = "3998" if use_3678 else "3987"
    exp_code = "3999" if use_3678 else "3988"
    got_code = "4001" if use_3678 else "3990"
    exp2_code = "4002" if use_3678 else "3991"
    res_code = "4004" if use_3678 else "3993"
    sep_code = "4021" if use_3678 else "4010"

    lines = [
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|Canister firmware         : 5.2.0.178",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|Midplane VPD structure    : 0x13",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|Midplane VPD CRC          : 0xAA7722D1",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|Midplane CPLD             : 0x20",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|PCM 1 firmware            : 3.0A|0.0F",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|PCM 2 firmware            : 3.0A|0.0F",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|PCM 1 VPD structure       : 0x05",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|PCM 2 VPD structure       : 0x05",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|PCM 1 VPD CRC             : 0x79BD5926",
        "2026-11-13 10:11:00|INFO|MainThread|check|0250|PCM 2 VPD CRC             : 0x79BD5926",
    ]
    for i in range(5):
        lines.append(f"2026-11-13 10:11:00|INFO|MainThread|check|0250|Fan Controller {i} config   : 0x636B4986")
        lines.append(f"2026-11-13 10:11:00|INFO|MainThread|check|0250|Fan Controller {i} deviceFW : 01.10")
    for s in (1, 2):
        for e in range(4):
            lines.append(
                f"2026-11-13 10:11:00|INFO|MainThread|check|0250|Sled {s} Element {e} Firmware : "
                f"5.2.0.178|BL=2.00|FC=0xFE7BC72{e}|VR=0x07|VC=0x170D03C{s}|CR=0x22|EV=0x80530002|SV=4.08.04-B86"
            )

    lines.extend([
        f"2026-11-13 10:12:00|INFO|mfg_vpd.py|4337|get_wwn: WWN = {wwn}",
        f"2026-11-13 10:12:00|INFO|mfg_vpd.py|3406|WWN: {wwn}",
        "2026-11-13 10:12:00|INFO|mfg_vpd.py|3429|Component name: manufacturing_datetime",
        f"2026-11-13 10:12:00|INFO|mfg_vpd.py|{check_code}|TWI bus 2 vpd_type 1: [bf2af6] ; want: [ok] -> match",
        f"2026-11-13 10:12:00|INFO|mfg_vpd.py|{check_code}|TWI bus 1 vpd_type 1: [bf2af6] ; want: [ok] -> match",
    ])

    midplane_specs = [
        (2, "enclosure_wwn", "CHECKING vpd type: 2, data_size: 8, PCD value(want): RENDER, data_type: Hex", wwn, wwn),
        (3, "chassis_serialnumber", "Checking vpd type: 3, data_size: 15, PCD value(want): RENDER, data_type: Ascii", target_sn, target_sn),
        (4, "midplane_serialnumber", "Checking vpd type: 4, data_size: 15, PCD value(want): RENDER, data_type: Ascii", "BAFVN26358364CA", "BAFVN26358364CA"),
        (5, "chassis_partnumber", "Checking vpd type: 5, data_size: 10, PCD value(want): F8JVR     , data_type: Ascii", "F8JVR     ", "F8JVR     "),
        (7, "enclosure_vendorid", "Checking vpd type: 7, data_size: 8, PCD value(want): DellEMC , data_type: Ascii", "DellEMC ", "DellEMC "),
        (8, "enclosure_productid", "Checking vpd type: 8, data_size: 8, PCD value(want): Array584, data_type: Ascii", "Array584", "Array584"),
    ]
    for vtype, cname, chk, want_val, val in midplane_specs:
        chk_line = chk[0].upper() + chk[1:]
        if vtype == 2:
            chk_line = "Checking vpd type: 2, data_size: 8, PCD value(want): RENDER, data_type: Hex"
        lines.extend([
            f"2026-11-13 10:12:01|DEBUG|mfg_vpd.py|3429|Component name: {cname}",
            f"2026-11-13 10:12:01|DEBUG|mfg_vpd.py|3430|{chk_line}",
            f"2026-11-13 10:12:01|DEBUG|mfg_vpd.py|3527|Changed want: {want_val}",
            f"2026-11-13 10:12:01|DEBUG|gemcli.py|0180|Sending GEM cmd set_midplanevpd {vtype} to device /dev/sg5, timeout limit: 20 seconds",
            f"2026-11-13 10:12:01|INFO|wbcli.py|0068|Command executed in wbcli is: sudo /usr/local/bin/wbcli /dev/sg5 'set_midplanevpd {vtype}'",
            f"2026-11-13 10:12:01|INFO|mfg_vpd.py|0203|cmd - set_midplanevpd {vtype}",
            "out - ",
            f"TWI bus 2 vpd_type {vtype}: [{val}]",
            f"TWI bus 1 vpd_type {vtype}: [{val}]",
            "err - ",
            f'2026-11-13 10:12:01|INFO|mfg_vpd.py|0509|Output of cmd "set_midplanevpd {vtype}" is ',
            f"TWI bus 2 vpd_type {vtype}: [{val}]",
            f"TWI bus 1 vpd_type {vtype}: [{val}]",
            f"2026-11-13 10:12:01|INFO|mfg_vpd.py|{check_code}|TWI bus 2 vpd_type {vtype}: [{val}]; want: [{val}] -> match",
            f"2026-11-13 10:12:01|INFO|mfg_vpd.py|{check_code}|TWI bus 1 vpd_type {vtype}: [{val}]; want: [{val}] -> match",
        ])

    lines.append("VPD 16 (1) - Midplane A - (bus=1 addr=ach off=0 size=4096)              + VPD 17 (1) - Midplane B -")
    for off in range(0, 0xD0, 0x10):
        full, _ = _hex_row(off, 0x30)
        lines.append(f"{full} | right col {off:04x}")

    lines.extend([
        "2026-11-13 10:12:51|INFO|mfg_vpd.py|3896|Reading customer VPD (ID = 18) ...",
        "2026-11-13 10:12:51|INFO|mfg_vpd.py|0180|Sending GEM cmd vpd 18 to device /dev/sg5, timeout limit: 60 seconds",
        "2026-11-13 10:12:51|INFO|mfg_vpd.py|0068|Command executed in wbcli is: sudo /usr/local/bin/wbcli /dev/sg5 'vpd 18'",
        "2026-11-13 10:12:51|INFO|mfg_vpd.py|0608|VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
        "2026-11-13 10:12:51|DEBUG|mfg_vpd.py|0609|Header: VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
    ])
    for off in (*range(0, 0xC0, 0x10), 0x350, 0x360, 0x370, 0x380, 0x390):
        full, _ = _hex_row(off, 0x41)
        lines.append(f"2026-11-13 10:12:51|INFO|mfg_vpd.py|0509|{full}")

    lines.extend([
        f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{hdr_code}|Checking chassis customer VPD (ID = 18) ...",
        f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{sub_code}|Name                Offset  Value",
        f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{rule_code}|-----------------------------------------------------------------------------",
    ])
    cust_specs = [
        ("FRUID Ver", "2, want: 02 01, type: Hex", "FRUID Ver           0x0000  02 01", "02 01", None),
        ("oem_id", "3, want: BC 30 5B, type: Hex", "OEM ID              0x0002  bc 30 5b", "BC 30 5B", None),
        ("config_selector", "2, want: 20 00, type: Hex", "Config Selector     0x0005  20 00", "20 00", None),
        ("reserved", "1, want: 00, type: Hex", "Reserved            0x0007  00", "00", None),
        ("part_number", "32, want: F8JVR, type: Ascii", "Seagate PN          0x0008  46 38 4a 56 52", "46 38 4a 56 52", "F8JVR"),
        ("serial_number", "32, want: RENDER:FRU-SN, type: Ascii", "Seagate SN          0x0028  53 47", "53 47", target_sn),
        ("revision", "16, want: RENDER:FRU-REV, type: Ascii", "Revision            0x0048  43", "43", "C"),
        ("customer_pn", "32, want: F8JVR, type: Ascii", "Customer/FRU PN     0x0058  46 38 4a 56 52", "46 38 4a 56 52", "F8JVR"),
        ("customer_sn", "32, want: RENDER:FRU-CSN, type: Ascii", "Customer/FRU SN     0x0078  56 4e", "56 4e", "VN0F8JVR7FVSG6BA0003A00"),
        ("customer_rev", "16, want: RENDER:FRU-CREV, type: Ascii", "Customer/FRU Rev    0x0098  41 30 30", "41 30 30", "A00"),
        ("crc", "4, want: RENDER, type: Hex", "CRC 32              0x00a8  38 5c 7a 89", "38 5c 7a 89", None),
        ("tla_pn", "32, want: 00, type: Hex", "TLA PN              0x0300  00", "00", None),
        ("tla_sn", "32, want: 00, type: Hex", "TLA SN              0x0320  00", "00", None),
        ("tla_pid", "32, want: 00, type: Hex", "TLA PID             0x0340  00", "00", None),
        ("fru_description", "64, want: ASSY,CHAS,RKMNT,5U84NPCM, type: Ascii", "FRU Description     0x0360  41 53", "41 53", "ASSY,CHAS,RKMNT,5U84NPCM"),
    ]
    for fname, spec, val_row, exp_row, ascii_val in cust_specs:
        lines.append(f"2026-11-13 10:12:52|DEBUG|mfg_vpd.py|{name_code}|name: {fname}, size: {spec}")
        if ascii_val is not None:
            lines.append(f"2026-11-13 10:12:52|DEBUG|mfg_vpd.py|1529|Converted {ascii_val} to {exp_row}")
        lines.append(f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{val_code}|{val_row}")
        lines.append(f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{exp_code}|                 expected:  {exp_row}")
        if ascii_val is not None:
            lines.append(f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{got_code}|                      got:  [{ascii_val}]")
            lines.append(f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{exp2_code}|                 expected:  [{ascii_val}]")
        lines.append(f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{res_code}|result: match")
        lines.append(f"2026-11-13 10:12:52|INFO|mfg_vpd.py|{sep_code}|-----------------------------------------------------------------------------")

    # Add expander discovery in scrambled order to verify sorting 0..7
    for exp_id in (6, 7, 2, 3, 0, 1, 4, 5):
        lines.append(
            f"2026-11-13 10:13:0{exp_id}|INFO|mfg_vpd.py|{check_code}|exp:{exp_id}: vpd_type 2: [500c0ff08364ca0{exp_id}]; want: [RENDER] -> skip_blacklist"
        )
    return lines


def _sample_f8jvr_s06_lines():
    lines = []
    for exp_id in (6, 7, 2, 3, 0, 1, 4, 5):
        lines.append(f"exp:{exp_id}: VPD 48 (1) - Canister - (bus=0 addr=a0h off=0 size=1008)         | right hdr")
        for off in range(0, 0x80, 0x10):
            full, _ = _hex_row(off, 0x45 + exp_id)
            lines.append(f"{full} | right {exp_id}")
    return lines


def _sample_f8jvr_enc_lines(include_slave_noise=True):
    lines = []
    if include_slave_noise:
        for idx, vpd_id in enumerate(range(122, 127), 1):
            lines.append(f"VPD {vpd_id} (0) - Fan Controller VPD {idx} - (bus=32 addr={21 + idx:02x}h off=0 size=256)")
            lines.append("Could not read VPD from slave")
        lines.append("exp:0: VPD 122 (0) - Fan Controller VPD 1 - (bus=0 addr=00h off=0 size=0)")
        lines.append("exp:0: Region not configured")
    for idx, vpd_id in enumerate((124, 122, 126, 123, 125)):
        fan_no = vpd_id - 121
        lines.append(f"VPD {vpd_id} (0) - Fan Controller VPD {fan_no} - (bus=32 addr={21 + fan_no:02x}h off=0 size=256)")
        for off in range(0, 0x60, 0x10):
            _, hex_only = _hex_row(off, 0x50 + fan_no)
            lines.append(hex_only)
    return lines


def _write_synthetic_f8jvr_unit(root_dir, *, target_sn="SGFVN26468364CA", folder_pn="7PNTN", fan_in_s06=False, include_enc=True):
    unit_dir = Path(root_dir) / f"jbod_cto_test_uut0_{folder_pn}_{target_sn}_20261113-100115"
    job_dir = unit_dir / "job-2026-11-13T10.05-a4e3a2c"
    tr_dir = job_dir / "test-results"
    step02 = tr_dir / "02-_CTP_testcases_mfg-test_check_and_load_fw_test.py_CheckAndLoadFWTest.test_check_and_load_fw_-e630"
    step06 = tr_dir / "06-_CTP_testcases_mfg-test_write_vpd.py_write_vpd.test_write_vpd_-e630"
    step07 = tr_dir / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"

    _write_text(
        unit_dir / f"{unit_dir.name}.log",
        f"2026-11-13 10:01:15| SUM | UUT Part number entered is valid - {folder_pn}\n"
        f"2026-11-13 10:01:20| DEBUG | Input Dict - {{'uut_pn': '{folder_pn}', 'employee_id': 'V1802359'}}\n"
        "2026-11-13 10:01:15| SUM | Local start time: 2026-11-13 10:01:15\n"
        "2026-11-13 10:15:52| SUM | Local end time: 2026-11-13 10:15:52\n"
        "2026-11-13 10:15:52| SUM | Test duration: 0 days 0 hours 14 minutes 37 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116172\nSERIAL_NUMBER:\n- {target_sn}\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(job_dir / "results.json", '{"time": 877.0, "pass": 12, "failures": 0, "errors": 0, "skip": 0, "total": 12}')
    _write_text(
        step02 / "debug.log",
        "|0250|Midplane VPD structure    : 0x13\n|0250|Sled 1 Element 0 Firmware : 5.2.0.178\n",
    )
    s06_lines = _sample_f8jvr_s06_lines()
    if fan_in_s06:
        for idx in range(5):
            vpd_id = 122 + idx
            s06_lines.append(f"VPD {vpd_id} (0) - Fan Controller VPD {idx + 1} - (bus=32 addr={22 + idx:02x}h off=0 size=256) | right hdr")
            for off in range(0, 0x60, 0x10):
                full, _ = _hex_row(off, 0x51 + idx)
                s06_lines.append(f"{full} | right fan")
    _write_text(step06 / "debug.log", "\n".join(s06_lines) + "\n")
    _write_text(step07 / "debug.log", "\n".join(_sample_f8jvr_s07_lines(target_sn=target_sn)) + "\n")

    if include_enc:
        _write_text(unit_dir / "enc_logs" / "20261113-101446-gem0-gem_info.log", "\n".join(_sample_f8jvr_enc_lines()[:12]) + "\n")
        _write_text(unit_dir / "enc_logs" / "20261113-101514-gem1-gem_info.log", "\n".join(_sample_f8jvr_enc_lines()) + "\n")
    return unit_dir, step06 / "debug.log", step07 / "debug.log"


class DellF8jvrReportsTest(unittest.TestCase):
    def test_f8jvr_detection_from_step07_even_when_folder_says_7pntn(self):
        s07_f8jvr = _sample_f8jvr_s07_lines()
        s07_7pntn = [
            "|3903|name: part_number, size: 32, want: 1110469-02, type: Ascii",
            "|3903|name: customer_pn, size: 32, want: 7PNTN, type: Ascii",
            "|3430|Checking vpd type: 5, data_size: 10, PCD value(want): 1110097-01, data_type: Ascii",
        ]
        s07_w47dg = [
            "|3903|name: part_number, size: 32, want: W47DG, type: Ascii",
            "|3430|Checking vpd type: 5, data_size: 10, PCD value(want): W47DG, data_type: Ascii",
        ]

        self.assertEqual(
            chassis_5u.detect_chassis_5u_pn(None, "jbod_cto_test_uut0_7PNTN_SGFVN26468364CA_20261113-100115", "7PNTN", s07_lines=s07_f8jvr),
            "F8JVR",
        )
        self.assertEqual(
            chassis_5u.detect_chassis_5u_pn(None, "jbod_cto_test_uut0_F8JVR_SGFVN26468364CA_20261113-100115", "F8JVR", s07_lines=()),
            "F8JVR",
        )
        self.assertEqual(
            chassis_5u.detect_chassis_5u_pn(None, "jbod_cto_test_uut0_7PNTN_SGFVN26428364DE_20261024-074325", "7PNTN", s07_lines=s07_7pntn),
            "7PNTN",
        )
        self.assertEqual(
            chassis_5u.detect_chassis_5u_pn(None, "jbod_cto_test_uut0_W47DG_SGFVN26418364D7_20261008-124933", "W47DG", s07_lines=s07_w47dg),
            "W47DG",
        )
        with patch.object(chassis_5u, "find_step_dir", side_effect=FileNotFoundError):
            self.assertTrue(app.check_is_chassis_5u_dell("unused", "jbod_uut0_f8jvr_SGFVN26468364CA"))
            self.assertTrue(app.check_is_chassis_5u_dell("unused", "renamed", "F8JVR"))

    def test_fw_snapshot_and_expander_wwns(self):
        s07_lines = _sample_f8jvr_s07_lines()
        fw = chassis_5u.extract_f8jvr_fw_snapshot(s07_lines)
        self.assertEqual(len(fw), 27)
        self.assertEqual(fw[0], "Midplane VPD structure    : 0x13")
        self.assertEqual(fw[3], "PCM 1 firmware            : 3.0A|0.0F")
        self.assertIn("Fan Controller 4 deviceFW : 01.10", fw)
        self.assertIn("5.2.0.178|BL=2.00", fw[-1])

        wwns = chassis_5u.extract_f8jvr_expander_wwns(s07_lines)
        self.assertEqual(
            wwns,
            [f"gncli exp:{i} set_ebodvpd 2 500c0ff08364ca0{i}" for i in range(8)],
        )
        wwns_3673 = chassis_5u.extract_f8jvr_expander_wwns(_sample_f8jvr_s07_lines(use_3678=False))
        self.assertEqual(wwns_3673, wwns)

        with self.assertRaisesRegex(ValueError, "missing FW field 'PCM 1 firmware'"):
            chassis_5u.extract_f8jvr_fw_snapshot([l for l in s07_lines if "PCM 1 firmware" not in l])
        with self.assertRaisesRegex(ValueError, "conflicting FW field 'PCM 1 firmware'"):
            chassis_5u.extract_f8jvr_fw_snapshot([*s07_lines, "|0250|PCM 1 firmware            : 9.9Z|0.00"])
        with self.assertRaisesRegex(ValueError, "missing WWN for exp:7"):
            chassis_5u.extract_f8jvr_expander_wwns([l for l in s07_lines if "exp:7: vpd_type 2" not in l])

    def test_vpd16_vpd18_canister_vpd48_and_midplane_blocks(self):
        s07_lines = _sample_f8jvr_s07_lines()
        s06_lines = _sample_f8jvr_s06_lines()

        v16 = chassis_5u.extract_f8jvr_vpd16(s07_lines)
        self.assertEqual(v16[0], "VPD 16 (1) - Midplane A - (bus=1 addr=ach off=0 size=4096)")
        self.assertEqual([r[:5] for r in v16[1:]], [f"{o:04x}:" for o in range(0, 0xA0, 0x10)])
        self.assertTrue(all("right col" not in r for r in v16))

        v18 = chassis_5u.extract_f8jvr_vpd18(s07_lines)
        self.assertEqual([r[:11] for r in v18[:2]], ["|0608|VPD 1", "|0609|Heade"])
        self.assertEqual(len(v18), 16)  # 2 headers + 0000..00a0 (11) + 0360..0380 (3)
        self.assertTrue(v18[-1].startswith("|0509|0380:"))

        v48 = chassis_5u.extract_f8jvr_canister_vpd48(s06_lines)
        self.assertEqual(len(v48), 8)
        for exp_id, blk in enumerate(v48):
            self.assertTrue(blk[0].startswith(f"exp:{exp_id}: VPD 48 (1) - Canister"))
            self.assertEqual([r[:5] for r in blk[1:]], [f"{o:04x}:" for o in range(0, 0x70, 0x10)])
            self.assertTrue(all("right" not in r for r in blk))

        mp = chassis_5u.extract_f8jvr_midplane_blocks(s07_lines, target_sn="SGFVN26468364CA")
        self.assertEqual(len(mp), 5)
        self.assertTrue(mp[0][0].startswith("|4337|get_wwn: WWN = 500c0ff08364ca3c"))
        self.assertTrue(mp[0][1].startswith("|3406|WWN: 500c0ff08364ca3c"))
        self.assertTrue(any("Component name: chassis_serialnumber" in r for r in mp[1]))
        self.assertTrue(any("Component name: enclosure_productid" in r for r in mp[4]))

        with self.assertRaisesRegex(ValueError, "does not match target SN"):
            chassis_5u.extract_f8jvr_midplane_blocks(s07_lines, target_sn="WRONG_SN")

    def test_customer_validation_and_fan_vpd_sources(self):
        s07_lines = _sample_f8jvr_s07_lines()
        cust = chassis_5u.extract_f8jvr_customer_validation(s07_lines, target_sn="SGFVN26468364CA")
        self.assertEqual(cust[0], "|3898|Checking chassis customer VPD (ID = 18) ...")
        self.assertFalse(any("Converted " in r for r in cust))
        self.assertEqual(sum(1 for r in cust if "|3908|name:" in r), 15)
        self.assertTrue(cust[-2].endswith("result: match"))

        # Legacy codes must work identically without crossing into ID = 19
        s07_legacy = _sample_f8jvr_s07_lines(use_3678=False)
        cust_leg = chassis_5u.extract_f8jvr_customer_validation(s07_legacy, target_sn="SGFVN26468364CA")
        self.assertEqual(cust_leg[0], "|3893|Checking chassis customer VPD (ID = 18) ...")

        with self.assertRaisesRegex(ValueError, "does not match target SN"):
            chassis_5u.extract_f8jvr_customer_validation(s07_lines, target_sn="WRONG_SN")
        with self.assertRaisesRegex(ValueError, "missing or out-of-order Customer VPD 18"):
            chassis_5u.extract_f8jvr_customer_validation([l for l in s07_lines if "name: customer_sn" not in l])

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_f8jvr_unit(tmp, fan_in_s06=False, include_enc=True)
            fan_enc = chassis_5u.extract_f8jvr_fan_vpd([], str(unit_dir))
            self.assertEqual([b[0].split()[1] for b in fan_enc], ["122", "123", "124", "125", "126"])
            for blk in fan_enc:
                self.assertEqual([r[:5] for r in blk[1:]], ["0000:", "0010:", "0020:", "0030:", "0040:", "0050:"])
                self.assertTrue(all(len(r) == 71 for r in blk[1:]))

            unit_s06, s06_path, _ = _write_synthetic_f8jvr_unit(tmp + "_s06", fan_in_s06=True, include_enc=False)
            s06_lines = Path(app.to_long_path(str(s06_path))).read_text(encoding="utf-8").splitlines()
            fan_s06 = chassis_5u.extract_f8jvr_fan_vpd(s06_lines, str(unit_s06))
            self.assertEqual([b[0].split()[1] for b in fan_s06], ["122", "123", "124", "125", "126"])
            self.assertTrue(all("right" not in r for b in fan_s06 for r in b))

    def test_end_to_end_folder_zip_and_fail_before_write(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_f8jvr_unit(tmp, fan_in_s06=False, include_enc=True)
            zip_path = Path(tmp) / f"{unit_dir.name}.zip"
            with zipfile.ZipFile(app.to_long_path(str(zip_path)), "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for root_p, _, files in os.walk(app.to_long_path(str(unit_dir))):
                    root_plain = app.from_long_path(root_p)
                    for fname in files:
                        src = os.path.join(root_p, fname)
                        arc = os.path.relpath(os.path.join(root_plain, fname), unit_dir)
                        zf.write(src, arc)

            out_dir = Path(tmp) / "out_dir"
            out_zip = Path(tmp) / "out_zip"
            res_dir = app.process_single_extraction(str(unit_dir), "SGFVN26468364CA", str(out_dir), quiet=True)
            res_zip = app.process_single_extraction(str(zip_path), "SGFVN26468364CA", str(out_zip), quiet=True)

            self.assertEqual(res_dir["unit_type"], "Chassis 5U")
            self.assertEqual(res_dir["warnings"], [])
            self.assertEqual(res_zip["warnings"], [])

            unit_out_dir = out_dir / "F8JVR_SGFVN26468364CA"
            unit_out_zip = out_zip / "F8JVR_SGFVN26468364CA"
            for fname in ("FW_SGFVN26468364CA.txt", "VPD_SGFVN26468364CA.txt"):
                b_dir = (unit_out_dir / fname).read_bytes()
                b_zip = (unit_out_zip / fname).read_bytes()
                self.assertEqual(b_dir, b_zip)
                self.assertIn(b"\r\n", b_dir)
                self.assertFalse(b_dir.endswith(b"\r\n"))
                for line in b_dir.decode("utf-8").splitlines():
                    self.assertEqual(line, line.rstrip())

            sample_dir = Path(tmp) / "sample"
            shutil.copytree(unit_out_dir, sample_dir)
            matched, _ = app.compare_with_golden_sample(str(unit_out_dir), str(sample_dir))
            self.assertTrue(matched)
            (sample_dir / "VPD_SGFVN26468364CA.txt").write_text("tampered\n", encoding="utf-8")
            matched_after, _ = app.compare_with_golden_sample(str(unit_out_dir), str(sample_dir))
            self.assertFalse(matched_after)

        # Fail before write when Fan VPD is missing in both Step 06 and enc_logs
        with _long_temp_dir() as tmp_err1:
            unit_dir, _, _ = _write_synthetic_f8jvr_unit(tmp_err1, fan_in_s06=False, include_enc=False)
            out_err = Path(tmp_err1) / "out"
            with self.assertRaisesRegex(ValueError, "missing Fan Controller VPD"):
                app.process_single_extraction(str(unit_dir), "SGFVN26468364CA", str(out_err), quiet=True)
            self.assertFalse((out_err / "F8JVR_SGFVN26468364CA").exists())
            self.assertFalse((out_err / "SGFVN26468364CA").exists())

        # Fail before write when a Customer VPD field is missing
        with _long_temp_dir() as tmp_err2:
            unit_dir, _, s07_path = _write_synthetic_f8jvr_unit(tmp_err2, fan_in_s06=False, include_enc=True)
            s07_txt = Path(app.to_long_path(str(s07_path))).read_text(encoding="utf-8")
            _write_text(s07_path, s07_txt.replace("name: fru_description", "name: skipped"))
            out_err2 = Path(tmp_err2) / "out"
            with self.assertRaisesRegex(ValueError, "Customer VPD 18"):
                app.process_single_extraction(str(unit_dir), "SGFVN26468364CA", str(out_err2), quiet=True)
            self.assertFalse((out_err2 / "SGFVN26468364CA").exists())


if __name__ == "__main__":
    unittest.main()
