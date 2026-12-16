import contextlib
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import extract_mfg_logs as app
from module import extract_iom_6ghwj as iom_me5


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="xr0pc_test_")
    try:
        yield tmp
    finally:
        shutil.rmtree(app.to_long_path(tmp), ignore_errors=True)


def _write_text(path_obj, text):
    long_p = app.to_long_path(str(path_obj))
    os.makedirs(os.path.dirname(long_p), exist_ok=True)
    with open(long_p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _build_s02_lines(fw_a="5.2.0.178", fw_b="5.2.0.178"):
    lines = [
        "2026-11-18 17:17:10|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0077|Device: sg1",
        "2026-11-18 17:17:10|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0083|Controller ID: A",
        "2026-11-18 17:17:11|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0077|Device: sg2",
        "2026-11-18 17:17:11|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0083|Controller ID: B",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0180|Sending GEM cmd ver to device /dev/sg1, timeout limit: 20 seconds",
        f"2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware         : {fw_a}",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware date    : Nov  2 2022 04:58:12",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Revision control hash     : 30e341ea15a33ea58e6bc66fd6ba6cc5d6440522",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Product build type        : sbb_sas",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister bootloader       : 2.00",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister config CRC       : 0x2FDF6DAF",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD structure    : 0x06",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD CRC          : 0xD5F28E7A",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister CPLD             : 0x20.00",
        "2026-11-18 17:17:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister Power CPLD       : Not present",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0180|Sending GEM cmd ver to device /dev/sg2, timeout limit: 20 seconds",
        f"2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware         : {fw_b}",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware date    : Nov  2 2022 04:58:12",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Revision control hash     : 30e341ea15a33ea58e6bc66fd6ba6cc5d6440522",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Product build type        : sbb_sas",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister bootloader       : 2.00",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister config CRC       : 0x2FDF6DAF",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD structure    : 0x06",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD CRC          : 0xD5F28E7A",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister CPLD             : 0x20.00",
        "2026-11-18 17:17:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister Power CPLD       : Not present",
    ]
    for idx, (ctrl, fw) in enumerate((("ctrla", fw_a), ("ctrlb", fw_b))):
        for compt, enc, pcd in (
            ("canister_bootloader", "2.00", "2.00"),
            ("canister_fw", fw, fw),
            ("canister_vpd_crc", "0xD5F28E7A", "d5f28e7a"),
            ("canister_vpd_structure", "0x06", "06"),
            ("canister_config_crc", "0x2FDF6DAF", "2fdf6daf"),
            ("canister_cpld", "0x20.00", "20.00"),
        ):
            lines.extend([
                f"2026-11-18 17:18:15|INFO    |MainThread  |mfg_lib.config_checks|config_checks.py|0573|FW match: Component: {ctrl} {idx}",
                f"\tFW Compt.: {compt}",
                f"\tEnclosure: {enc}",
                f"\tPCD: {pcd}",
                "",
            ])
    lines.append("2026-11-18 17:18:16|DEBUG   |MainThread  |mfg_lib.config_checks|config_checks.py|0589|Files to load: {}")
    return lines


def _build_s07_canister_block(serial, controller):
    vpd = bytearray([0xFF] * 0x400)
    vpd[0x00:0x08] = bytes.fromhex("0201000000000000")
    vpd[0x08:0x28] = b"204629100-00".ljust(32, b"\x00")
    vpd[0x28:0x48] = serial.encode("ascii").ljust(32, b"\x00")[:32]
    vpd[0x58:0x78] = b"XR0PC".ljust(32, b"\x00")
    vpd[0x360:0x3A0] = b"ASSY,ENCL,IOM,ME5,2U".ljust(64, b"\x00")

    rows = [
        "2026-11-18 17:20:00|INFO    |MainThread  |ctp.gem.gemcli|gemcli.py      |0608|VPD 49 (1) - Canister Customer - (bus=3 addr=a0h off=1024 size=7168)",
        "2026-11-18 17:20:00|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0609|Header: VPD 49 (1) - Canister Customer - (bus=3 addr=a0h off=1024 size=7168)",
    ]
    for off in range(0x0000, 0x0400, 0x10):
        chunk = vpd[off : off + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in chunk)
        rows.append(
            f"2026-11-18 17:20:00|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0509|{off:04x}: {hex_part}  {asc}"
        )

    sep = "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4021|-----------------------------------------------------------------------------"
    rows.extend([
        f"2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3898|Checking {controller} customer VPD (ID = 49) ...",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3899|Name                Offset  Value",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3900|-----------------------------------------------------------------------------",
        "2026-11-18 17:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: serial_number, size: 32, want: RENDER:ISA-SN, type: Ascii",
        f"2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{serial}]",
        f"2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4002|                 expected:  [{serial}]",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-18 17:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: customer_pn, size: 32, want: XR0PC, type: Ascii",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [XR0PC]",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-18 17:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: fru_description, size: 64, want: ASSY,ENCL,IOM,ME5,2U, type: Ascii",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [ASSY,ENCL,IOM,ME5,2U]",
        "2026-11-18 17:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-18 17:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: after_fru, size: 1, want: 00, type: Hex",
    ])
    return rows


def _write_synthetic_xr0pc_unit(root_dir, sn_a="SAFVN26478368EC", sn_b="SAFVN26478368EA", *, folder_name=None):
    if folder_name is None:
        folder_name = f"jbod_cto_test_uut0_XR0PC_{sn_a}_{sn_b}_20261118-171508"
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-11-18T17.18-c3d4e5f"
    tr_dir = job_dir / "test-results"
    step02 = tr_dir / "02-_CTP_testcases_mfg-test_check_and_load_fw_test.py_CheckAndLoadFWTest.test_check_and_load_fw_-e630"
    step07 = tr_dir / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"

    _write_text(
        unit_dir / f"{folder_name}.log",
        "2026-11-18 17:15:08| SUM | UUT Part number entered is valid - XR0PC\n"
        "2026-11-18 17:15:09| SUM | Local start time: 2026-11-18 17:15:08\n"
        "2026-11-18 17:24:30| SUM | Local end time: 2026-11-18 17:24:30\n"
        "2026-11-18 17:24:30| SUM | Test duration: 0 days 0 hours 9 minutes 22 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116181\nSERIAL_NUMBER:\n- {sn_a}\n- {sn_b}\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(job_dir / "results.json", '{"time": 562.0, "pass": 12, "failures": 0, "errors": 0, "skip": 0, "total": 12}')
    _write_text(step02 / "debug.log", "\n".join(_build_s02_lines()) + "\n")
    s7_lines = [
        "2026-11-18 17:19:50|DEBUG   |MainThread  |avocado.test|parameters.py  |0143|PARAMS (key=pn, path=*, default=) => 'XR0PC'",
        "2026-11-18 17:19:52|INFO    |MainThread  |ctp.pcd.pcd_unitconfig|pcd_unitconfig.py|0081|Initializing PCD Object - XR0PC (pfru)",
    ] + _build_s07_canister_block(sn_a, "ctrla") + _build_s07_canister_block(sn_b, "ctrlb")
    _write_text(step07 / "debug.log", "\n".join(s7_lines) + "\n")
    return unit_dir, step02 / "debug.log", step07 / "debug.log"


class IomXr0pcReportTest(unittest.TestCase):
    def test_pn_detection_and_separation_from_6ghwj_and_rpc73(self):
        with patch.object(iom_me5, "find_step_dir", side_effect=FileNotFoundError):
            for pn in ("XR0PC", "0XR0PC", "DH-XR0PC"):
                self.assertTrue(iom_me5.check_is_iom_xr0pc(None, "custom_run", pn), msg=pn)
                self.assertFalse(iom_me5.check_is_iom_6ghwj(None, "custom_run", pn), msg=pn)
                self.assertEqual(iom_me5.detect_iom_me5_pn(None, "custom_run", pn), "XR0PC", msg=pn)

            self.assertTrue(
                iom_me5.check_is_iom_xr0pc(None, "jbod_cto_test_uut0_XR0PC_SAFVN26478368EC_SAFVN26478368EA_20261118-171508")
            )
            self.assertTrue(iom_me5.check_is_iom_6ghwj(None, "custom_run", "6GHWJ"))
            self.assertFalse(iom_me5.check_is_iom_xr0pc(None, "custom_run", "6GHWJ"))

            for other_pkg, other_pn in (
                ("jbod_cto_test_uut0_RPC73_SAFVN26468368F7_SAFVN26468368F5", "RPC73"),
                ("jbod_cto_test_uut0_9D57G_SAFVN26468368ED_SAFVN26468368FF", "9D57G"),
                ("rbod_fin2_test_uut0_TD214_SAFVN2628836122_SAFVN262883610F", "TD214"),
                ("jbod_cto_test_uut0_G1JNY_SGFVN2646836208", "G1JNY"),
                ("jbod_cto_test_uut0_NP0W0_SGFVN2632836201", "NP0W0"),
                ("jbod_cto_test_uut0_W47DG_SGFVN26418364D7", "W47DG"),
                ("jbod_cto_test_uut0_7PNTN_SGFVN26468364CA", "7PNTN"),
                ("jbod_cto_test_uut0_F8JVR_SGFVN26468364CA", "F8JVR"),
                ("jbod_cto_test_uut0_11JVX_FTV0998648G00AH", "11JVX"),
                ("rbod_fin2_test_uut0_P61070-001_1VAD4YB007", "P61070-001"),
            ):
                self.assertFalse(iom_me5.check_is_iom_xr0pc(None, other_pkg, other_pn), msg=other_pn)

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_xr0pc_unit(tmp, folder_name="renamed_iom_run")
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(iom_me5.check_is_iom_xr0pc(tr_dir, "renamed_iom_run", ""))
            self.assertEqual(iom_me5.detect_iom_me5_pn(tr_dir, "renamed_iom_run", ""), "XR0PC")
            self.assertFalse(iom_me5.check_is_iom_xr0pc(tr_dir, "renamed_iom_run", "RPC73"))
            self.assertFalse(iom_me5.check_is_iom_xr0pc(tr_dir, "renamed_iom_run", "6GHWJ"))

    def test_dual_canister_timestamp_fw_match_clean_line40_and_zip_parity(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_xr0pc_unit(tmp)
            zip_path = Path(tmp) / f"{unit_dir.name}.zip"
            with zipfile.ZipFile(app.to_long_path(str(zip_path)), "w") as zf:
                for root, _, files in os.walk(app.to_long_path(str(unit_dir))):
                    for fn in files:
                        full_f = Path(app.from_long_path(root)) / fn
                        arcname = os.path.join(unit_dir.name, str(full_f.relative_to(unit_dir)))
                        zf.write(app.to_long_path(str(full_f)), arcname)

            # Target ctrla: SAFVN26478368EC
            res_a = app.process_single_extraction(str(unit_dir), "SAFVN26478368EC", str(Path(tmp) / "out_a"), quiet=True)
            self.assertEqual(res_a["unit_type"], "IOM XR0PC")
            self.assertEqual(res_a["controller"], "ctrla")
            self.assertEqual(res_a["warnings"], [])
            out_a = Path(res_a["out_dir"]) / "SAFVN26478368EC.txt"
            self.assertTrue(res_a["out_dir"].endswith("XR0PC_SAFVN26478368EC"))
            bytes_a = out_a.read_bytes()
            self.assertFalse(bytes_a.endswith(b"\r\n"))

            lines_a = bytes_a.decode("utf-8").split("\r\n")
            self.assertTrue(lines_a[0].startswith("|0250|Canister firmware"))
            self.assertEqual(lines_a[9], "")
            self.assertTrue(lines_a[10].startswith("2026-11-18 17:18:15|INFO    |MainThread  |mfg_lib.config_checks|config_checks.py|0573|FW match: Component: ctrla 0"))
            self.assertEqual(lines_a[39], "")
            self.assertTrue(lines_a[40].startswith("|0608|VPD 49 (1) - Canister Customer"))
            self.assertTrue(any(l.startswith("|0509|00d0:") for l in lines_a))
            self.assertTrue(any(l.startswith("|0509|03b0:") for l in lines_a))
            self.assertEqual(lines_a[64], "|3898|Checking ctrla customer VPD (ID = 49) ...")
            self.assertNotIn("Checking ctrlb", bytes_a.decode("utf-8"))
            self.assertNotIn("after_fru", bytes_a.decode("utf-8"))

            res_zip = app.process_single_extraction(str(zip_path), "SAFVN26478368EC", str(Path(tmp) / "out_zip"), quiet=True)
            self.assertEqual((Path(res_zip["out_dir"]) / "SAFVN26478368EC.txt").read_bytes(), bytes_a)
            self.assertFalse((Path(res_zip["out_dir"]) / "FW_VPD.txt").exists())

            golden_dir = Path(tmp) / "golden"
            golden_dir.mkdir(parents=True, exist_ok=True)
            (golden_dir / "FW_VPD.txt").write_bytes(bytes_a)
            ok, diffs = app.compare_with_golden_sample(res_zip["out_dir"], str(golden_dir))
            self.assertTrue(ok, msg=diffs)

            # Sibling ctrlb: SAFVN26478368EA
            res_b = app.process_single_extraction(str(unit_dir), "SAFVN26478368EA", str(Path(tmp) / "out_b"), quiet=True)
            self.assertEqual(res_b["unit_type"], "IOM XR0PC")
            self.assertEqual(res_b["controller"], "ctrlb")
            text_b = (Path(res_b["out_dir"]) / "SAFVN26478368EA.txt").read_text(encoding="utf-8")
            self.assertTrue(res_b["out_dir"].endswith("XR0PC_SAFVN26478368EA"))
            self.assertIn("2026-11-18 17:18:15|INFO    |MainThread  |mfg_lib.config_checks|config_checks.py|0573|FW match: Component: ctrlb 1", text_b)
            self.assertIn("|3898|Checking ctrlb customer VPD (ID = 49) ...", text_b)
            self.assertNotIn("Checking ctrla", text_b)

    def test_fail_before_write_on_wrong_sn_or_missing_offset(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, s7_path = _write_synthetic_xr0pc_unit(tmp)
            bad_out = Path(tmp) / "bad_sn"
            with self.assertRaises(ValueError):
                app.process_single_extraction(str(unit_dir), "SAFVN9999999999", str(bad_out), quiet=True)
            self.assertFalse((bad_out / "XR0PC_SAFVN9999999999").exists())
            self.assertFalse((bad_out / "SAFVN9999999999").exists())

            s7_clean = [l.rstrip("\r\n") for l in app.clean_log_lines(str(s7_path))]
            no_03b0 = [l for l in s7_clean if "|0509|03b0:" not in l]
            _write_text(s7_path, "\n".join(no_03b0) + "\n")
            bad_off_out = Path(tmp) / "bad_off"
            with self.assertRaises(ValueError):
                app.process_single_extraction(str(unit_dir), "SAFVN26478368EC", str(bad_off_out), quiet=True)
            self.assertFalse((bad_off_out / "XR0PC_SAFVN26478368EC").exists())


if __name__ == "__main__":
    unittest.main()
