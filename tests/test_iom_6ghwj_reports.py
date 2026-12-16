import contextlib
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import extract_mfg_logs as app
from module import extract_iom_6ghwj as iom_6ghwj


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="6ghwj_test_")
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
        "2026-11-11 03:18:10|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0077|Device: sg2",
        "2026-11-11 03:18:10|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0083|Controller ID: A",
        "2026-11-11 03:18:11|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0077|Device: sg3",
        "2026-11-11 03:18:11|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0083|Controller ID: B",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0180|Sending GEM cmd ver to device /dev/sg2, timeout limit: 20 seconds",
        f"2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware         : {fw_a}",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware date    : Nov  2 2022 04:58:12",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Revision control hash     : 30e341ea15a33ea58e6bc66fd6ba6cc5d6440522",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Product build type        : sbb_sas",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister bootloader       : 2.00",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister config CRC       : 0x2FDF6DAF",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD structure    : 0x06",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD CRC          : 0xD5F28E7A",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister CPLD             : 0x20.00",
        "2026-11-11 03:18:12|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister Power CPLD       : Not present",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0180|Sending GEM cmd ver to device /dev/sg3, timeout limit: 20 seconds",
        f"2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware         : {fw_b}",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister firmware date    : Nov  2 2022 04:58:12",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Revision control hash     : 30e341ea15a33ea58e6bc66fd6ba6cc5d6440522",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Product build type        : sbb_sas",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister bootloader       : 2.00",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister config CRC       : 0x2FDF6DAF",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD structure    : 0x06",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister VPD CRC          : 0xD5F28E7A",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister CPLD             : 0x20.00",
        "2026-11-11 03:18:15|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Canister Power CPLD       : Not present",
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
                f"2026-11-11 03:19:00|DEBUG   |MainThread  |check_and_load|fw.py          |0573|FW match: Component: {ctrl} {idx}",
                f"\tFW Compt.: {compt}",
                f"\tEnclosure: {enc}",
                f"\tPCD: {pcd}",
                "",
            ])
    lines.append("2026-11-11 03:19:01|DEBUG   |MainThread  |check_and_load|fw.py          |0589|Files to load: {}")
    return lines


def _build_s07_canister_block(serial, controller, *, validated_serial=None):
    vpd = bytearray([0xFF] * 0x400)
    vpd[0x00:0x08] = bytes.fromhex("0201000000000000")
    vpd[0x08:0x28] = b"204629100-00".ljust(32, b"\x00")
    vpd[0x28:0x48] = serial.encode("ascii").ljust(32, b"\x00")[:32]
    vpd[0x58:0x78] = b"XR0PC".ljust(32, b"\x00")
    vpd[0x360:0x3A0] = b"ASSY,ENCL,IOM,ME5,2U".ljust(64, b"\x00")

    rows = [
        "2026-11-11 03:20:00|INFO    |MainThread  |ctp.gem.gemcli|gemcli.py      |0608|VPD 49 (1) - Canister Customer - (bus=3 addr=a0h off=1024 size=7168)",
        "2026-11-11 03:20:00|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0609|Header: VPD 49 (1) - Canister Customer - (bus=3 addr=a0h off=1024 size=7168)",
    ]
    for off in range(0x0000, 0x0400, 0x10):
        chunk = vpd[off : off + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in chunk)
        rows.append(
            f"2026-11-11 03:20:00|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0509|{off:04x}: {hex_part}  {asc}"
        )

    sep = "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4021|-----------------------------------------------------------------------------"
    val_sn = validated_serial or serial
    rows.extend([
        f"2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3898|Checking {controller} customer VPD (ID = 49) ...",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3899|Name                Offset  Value",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3900|-----------------------------------------------------------------------------",
        "2026-11-11 03:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: serial_number, size: 32, want: RENDER:ISA-SN, type: Ascii",
        f"2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{val_sn}]",
        f"2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4002|                 expected:  [{val_sn}]",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-11 03:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: customer_pn, size: 32, want: XR0PC, type: Ascii",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [XR0PC]",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-11 03:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: fru_description, size: 64, want: ASSY,ENCL,IOM,ME5,2U, type: Ascii",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [ASSY,ENCL,IOM,ME5,2U]",
        "2026-11-11 03:20:01|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-11 03:20:01|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: after_fru, size: 1, want: 00, type: Hex",
    ])
    return rows


def _build_s07_lines(sn_a="SAFVN26468368F2", sn_b="SAFVN26468368F9", *, pn="6GHWJ"):
    lines = [
        f"2026-11-11 03:19:50|DEBUG   |MainThread  |avocado.test|parameters.py  |0143|PARAMS (key=pn, path=*, default=) => '{pn}'",
        f"2026-11-11 03:19:52|INFO    |MainThread  |ctp.pcd.pcd_unitconfig|pcd_unitconfig.py|0081|Initializing PCD Object - {pn} (pfru)",
    ]
    lines.extend(_build_s07_canister_block(sn_a, "ctrla"))
    lines.extend(_build_s07_canister_block(sn_b, "ctrlb"))
    return lines


def _write_synthetic_6ghwj_unit(root_dir, sn_a="SAFVN26468368F2", sn_b="SAFVN26468368F9", *, folder_name=None):
    if folder_name is None:
        folder_name = f"jbod_cto_test_uut0_6GHWJ_{sn_a}_{sn_b}_20261111-031658"
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-11-11T03.20-a1b2c3d"
    tr_dir = job_dir / "test-results"
    step02 = tr_dir / "02-_CTP_testcases_mfg-test_check_and_load_fw_test.py_CheckAndLoadFWTest.test_check_and_load_fw_-e630"
    step07 = tr_dir / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"

    _write_text(
        unit_dir / f"{folder_name}.log",
        "2026-11-11 03:16:58| SUM | UUT Part number entered is valid - 6GHWJ\n"
        "2026-11-11 03:16:59| SUM | Local start time: 2026-11-11 03:16:58\n"
        "2026-11-11 03:25:10| SUM | Local end time: 2026-11-11 03:25:10\n"
        "2026-11-11 03:25:10| SUM | Test duration: 0 days 0 hours 8 minutes 12 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116188\nSERIAL_NUMBER:\n- {sn_a}\n- {sn_b}\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(job_dir / "results.json", '{"time": 492.0, "pass": 12, "failures": 0, "errors": 0, "skip": 0, "total": 12}')
    _write_text(step02 / "debug.log", "\n".join(_build_s02_lines()) + "\n")
    _write_text(step07 / "debug.log", "\n".join(_build_s07_lines(sn_a, sn_b)) + "\n")
    return unit_dir, step02 / "debug.log", step07 / "debug.log"


class Iom6ghwjReportTest(unittest.TestCase):
    def test_pn_detection_and_non_collision(self):
        with patch.object(iom_6ghwj, "find_step_dir", side_effect=FileNotFoundError):
            for pn in ("6GHWJ", "06GHWJ", "DH-6GHWJ"):
                self.assertTrue(iom_6ghwj.check_is_iom_6ghwj(None, "custom_run", pn), msg=pn)
            self.assertTrue(
                iom_6ghwj.check_is_iom_6ghwj(None, "jbod_cto_test_uut0_6GHWJ_SAFVN26468368F2_SAFVN26468368F9_20261111-031658")
            )
            for other_pkg, other_pn in (
                ("jbod_cto_test_uut0_RPC73_SAFVN26468368F7_SAFVN26468368F5", "RPC73"),
                ("jbod_cto_test_uut0_9D57G_SAFVN26468368ED_SAFVN26468368FF", "9D57G"),
                ("rbod_fin2_test_uut0_TD214_SAFVN2628836122_SAFVN262883610F", "TD214"),
                ("jbod_cto_test_uut0_G1JNY_SGFVN2646836208", "G1JNY"),
                ("jbod_cto_test_uut0_WTK5R_SGFVN2646836208", "WTK5R"),
                ("jbod_cto_test_uut0_NP0W0_SGFVN2632836201", "NP0W0"),
                ("jbod_cto_test_uut0_W47DG_SGFVN26418364D7", "W47DG"),
                ("jbod_cto_test_uut0_7PNTN_SGFVN26468364CA", "7PNTN"),
                ("jbod_cto_test_uut0_F8JVR_SGFVN26468364CA", "F8JVR"),
                ("jbod_cto_test_uut0_11JVX_FTV0998648G00AH", "11JVX"),
                ("rbod_fin2_test_uut0_P61070-001_1VAD4YB007", "P61070-001"),
            ):
                self.assertFalse(iom_6ghwj.check_is_iom_6ghwj(None, other_pkg, other_pn), msg=other_pn)

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_6ghwj_unit(tmp, folder_name="renamed_iom_run")
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(iom_6ghwj.check_is_iom_6ghwj(tr_dir, "renamed_iom_run", ""))
            self.assertFalse(iom_6ghwj.check_is_iom_6ghwj(tr_dir, "renamed_iom_run", "RPC73"))

    def test_dual_canister_extraction_tab_delimiter_and_zip_parity(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_6ghwj_unit(tmp)
            zip_path = Path(tmp) / f"{unit_dir.name}.zip"
            with zipfile.ZipFile(app.to_long_path(str(zip_path)), "w") as zf:
                for root, _, files in os.walk(app.to_long_path(str(unit_dir))):
                    for fn in files:
                        full_f = Path(app.from_long_path(root)) / fn
                        arcname = os.path.join(unit_dir.name, str(full_f.relative_to(unit_dir)))
                        zf.write(app.to_long_path(str(full_f)), arcname)

            # Target ctrlb: SAFVN26468368F9
            res_b = app.process_single_extraction(str(unit_dir), "SAFVN26468368F9", str(Path(tmp) / "out_b"), quiet=True)
            self.assertEqual(res_b["unit_type"], "IOM 6GHWJ")
            self.assertEqual(res_b["controller"], "ctrlb")
            self.assertEqual(res_b["warnings"], [])
            out_b = Path(res_b["out_dir"]) / "SAFVN26468368F9.txt"
            self.assertTrue(res_b["out_dir"].endswith("6GHWJ_SAFVN26468368F9"))
            bytes_b = out_b.read_bytes()
            self.assertFalse(bytes_b.endswith(b"\r\n"))
            lines_b = bytes_b.decode("utf-8").split("\r\n")
            self.assertEqual(lines_b[39], "\t")
            self.assertIn("|0573|FW match: Component: ctrlb 1", lines_b)
            self.assertTrue(any(l.startswith("|0509|00d0:") for l in lines_b))
            self.assertTrue(any(l.startswith("|0509|03b0:") for l in lines_b))
            self.assertIn("|3898|Checking ctrlb customer VPD (ID = 49) ...", lines_b)
            self.assertNotIn("Checking ctrla", bytes_b.decode("utf-8"))
            self.assertNotIn("after_fru", bytes_b.decode("utf-8"))

            # ZIP input produces byte-identical output and passes golden compare
            res_zip = app.process_single_extraction(str(zip_path), "SAFVN26468368F9", str(Path(tmp) / "out_zip"), quiet=True)
            self.assertEqual((Path(res_zip["out_dir"]) / "SAFVN26468368F9.txt").read_bytes(), bytes_b)
            self.assertFalse((Path(res_zip["out_dir"]) / "FW_VPD.txt").exists())
            golden_dir = Path(tmp) / "golden"
            golden_dir.mkdir(parents=True, exist_ok=True)
            (golden_dir / "FW_VPD.txt").write_bytes(bytes_b)
            ok, diffs = app.compare_with_golden_sample(res_zip["out_dir"], str(golden_dir))
            self.assertTrue(ok, msg=diffs)

            # Sibling ctrla: SAFVN26468368F2
            res_a = app.process_single_extraction(str(unit_dir), "SAFVN26468368F2", str(Path(tmp) / "out_a"), quiet=True)
            self.assertEqual(res_a["unit_type"], "IOM 6GHWJ")
            self.assertEqual(res_a["controller"], "ctrla")
            text_a = (Path(res_a["out_dir"]) / "SAFVN26468368F2.txt").read_text(encoding="utf-8")
            self.assertTrue(res_a["out_dir"].endswith("6GHWJ_SAFVN26468368F2"))
            self.assertIn("|0573|FW match: Component: ctrla 0", text_a)
            self.assertIn("|3898|Checking ctrla customer VPD (ID = 49) ...", text_a)
            self.assertNotIn("Checking ctrlb", text_a)

    def test_fail_before_write_on_errors_and_missing_blocks(self):
        with _long_temp_dir() as tmp:
            unit_dir, s2_path, s7_path = _write_synthetic_6ghwj_unit(tmp)
            tr_dir = app.find_test_results_dir(str(unit_dir))

            bad_out = Path(tmp) / "bad_sn"
            with self.assertRaises(ValueError):
                app.process_single_extraction(str(unit_dir), "SAFVN9999999999", str(bad_out), quiet=True)
            self.assertFalse((bad_out / "6GHWJ_SAFVN9999999999").exists())
            self.assertFalse((bad_out / "SAFVN9999999999").exists())

            s7_clean = [l.rstrip("\r\n") for l in app.clean_log_lines(str(s7_path))]
            s2_clean = [l.rstrip("\r\n") for l in app.clean_log_lines(str(s2_path))]

            with self.assertRaises(ValueError):
                iom_6ghwj.extract_iom_6ghwj_vpd49(
                    [l.replace("got:  [SAFVN26468368F9]", "got:  [SAFVN0000000000]") for l in s7_clean],
                    "SAFVN26468368F9",
                )
            with self.assertRaises(ValueError):
                iom_6ghwj.extract_iom_6ghwj_vpd49([l for l in s7_clean if "|0509|00d0:" not in l], "SAFVN26468368F9")
            with self.assertRaises(ValueError):
                iom_6ghwj.extract_iom_6ghwj_vpd49([l for l in s7_clean if "|0509|03b0:" not in l], "SAFVN26468368F9")
            with self.assertRaises(ValueError):
                iom_6ghwj.extract_iom_6ghwj_vpd49(s7_clean[:-4], "SAFVN26468368F9")
            with self.assertRaises(ValueError):
                iom_6ghwj._extract_step02_canister_fw_and_match(
                    [l for l in s2_clean if "|0250|Canister CPLD" not in l],
                    "ctrlb",
                )
            with self.assertRaises(ValueError):
                iom_6ghwj._extract_step02_canister_fw_and_match(
                    [l for l in s2_clean if "|0573|FW match: Component: ctrlb" not in l],
                    "ctrlb",
                )

    def test_rpc73_non_regression_still_routes_to_extract_iom_rpc73(self):
        with _long_temp_dir() as tmp:
            pkg = Path(tmp) / "jbod_cto_test_uut0_RPC73_SAFVN26468368F7_SAFVN26468368F5"
            steps = pkg / "latest" / "test-results"
            (steps / "02-check_and_load_fw_test").mkdir(parents=True)
            (steps / "07-vpd_validation").mkdir(parents=True)
            _write_text(steps / "02-check_and_load_fw_test" / "debug.log", "|0250|Canister firmware : 1.00\n")

            vpd = bytearray(0x380)
            vpd[0x28:0x28 + 15] = b"SAFVN26468368F7"
            vpd_rows = ["|0608|VPD 49 (1) - Canister Customer", "|0609|Header: VPD 49 (1) - Canister Customer"]
            vpd_rows.extend(f"|0509|{off:04x}: {vpd[off:off+16].hex(' ')}  ................" for off in range(0, 0x380, 16))
            vpd_rows.extend([
                "|3898|Checking ctrla customer VPD (ID = 49) ...",
                "|3908|name: serial_number, size: 32",
                "|4001|got: [SAFVN26468368F7]",
                "|4004|result: match",
                "|4021|---",
                "|3908|name: revision, size: 16",
                "|4001|got: [B]",
                "|4004|result: match",
                "|4021|---",
                "|3908|name: customer_pn, size: 32",
                "|4001|got: [RPC73]",
                "|4004|result: match",
                "|4021|---",
                "|3908|name: fru_description, size: 64",
                "|4001|got: [EBOD]",
                "|4004|result: match",
                "|4021|---",
            ])
            _write_text(steps / "07-vpd_validation" / "debug.log", "\n".join(vpd_rows) + "\n")

            res = app.process_single_extraction(str(pkg), "SAFVN26468368F7", str(Path(tmp) / "out"), quiet=True)
            self.assertEqual(res["unit_type"], "IOM RPC73")


if __name__ == "__main__":
    unittest.main()
