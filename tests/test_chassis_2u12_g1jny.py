import contextlib
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import extract_mfg_logs as app
from module import extract_chassis_2u12 as chas_2u12


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="2u12_test_")
    try:
        yield tmp
    finally:
        shutil.rmtree(app.to_long_path(tmp), ignore_errors=True)


def _write_text(path_obj, text):
    long_p = app.to_long_path(str(path_obj))
    os.makedirs(os.path.dirname(long_p), exist_ok=True)
    with open(long_p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _build_vpd18_dump_lines(pn="G1JNY", sn="SGFVN2646836208", csn="VN0G1JNY7FVSG6B90003A00", desc="ASSY,CHAS,RKMNT,2U12NPCM"):
    """Build synthetic |0608|/|0609|/|0509|0000..03f0 VPD 18 Midplane Customer A dump."""
    buf = bytearray([0xFF] * 0x400)
    buf[0:8] = bytes.fromhex("0201bc305b200000")
    buf[8:40] = pn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[40:72] = sn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[72:88] = b"B".ljust(16, b"\x00")
    buf[88:120] = pn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[120:152] = csn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[152:168] = b"A00".ljust(16, b"\x00")
    buf[168:172] = bytes.fromhex("8b3541ae")
    for off in range(0x300, 0x3A0):
        buf[off] = 0x00
    buf[0x360:0x3A0] = desc.encode("ascii").ljust(64, b"\x00")[:64]

    lines = [
        "2026-11-11 12:41:09|INFO    |MainThread  |ctp.gem.gemcli|gemcli.py      |0608|VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
        "2026-11-11 12:41:09|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0609|Header: VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
    ]
    for off in range(0x0000, 0x0400, 0x10):
        chunk = buf[off : off + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in chunk)
        lines.append(
            f"2026-11-11 12:41:09|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0509|{off:04x}: {hex_part}  {asc}"
        )
    return lines


def _build_cust_vpd_table_lines(vpd_id=18, pn="G1JNY", sn="SGFVN2646836208", csn="VN0G1JNY7FVSG6B90003A00", desc="ASSY,CHAS,RKMNT,2U12NPCM"):
    sep = "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4021|-----------------------------------------------------------------------------"
    pn_hex = " ".join(f"{b:02x}" for b in pn.encode("ascii").ljust(32, b"\x00")[:32])
    sn_hex = " ".join(f"{b:02x}" for b in sn.encode("ascii").ljust(32, b"\x00")[:32])
    csn_hex = " ".join(f"{b:02x}" for b in csn.encode("ascii").ljust(32, b"\x00")[:32])
    desc_hex = " ".join(f"{b:02x}" for b in desc.encode("ascii").ljust(64, b"\x00")[:64])

    return [
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3898|Checking chassis customer VPD (ID = {vpd_id}) ...",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3899|Name                Offset  Value",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3900|-----------------------------------------------------------------------------",
        "2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: FRUID Ver, size: 2, want: 02 01, type: Hex",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|FRUID Ver           0x0000  02 01",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3999|                 expected:  02 01",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        f"2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: part_number, size: 32, want: {pn}, type: Ascii",
        f"2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |1529|Converted {pn} to {pn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|Part Number         0x0008  {pn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3999|                 expected:  {pn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{pn}]",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4002|                 expected:  [{pn}]",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: serial_number, size: 32, want: RENDER:FRU-SN, type: Ascii",
        f"2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |1529|Converted {sn} to {sn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|Serial Number       0x0028  {sn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3999|                 expected:  {sn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{sn}]",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4002|                 expected:  [{sn}]",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        f"2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: customer_sn, size: 32, want: RENDER:FRU-CSN, type: Ascii",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|Customer SN         0x0078  {csn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3999|                 expected:  {csn_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{csn}]",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4002|                 expected:  [{csn}]",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        f"2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: fru_description, size: 64, want: {desc}, type: Ascii",
        f"2026-11-11 12:41:10|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |1529|Converted {desc} to {desc_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|FRU Description     0x0360  {desc_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3999|                 expected:  {desc_hex}",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{desc}]",
        f"2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4002|                 expected:  [{desc}]",
        "2026-11-11 12:41:10|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
    ]


def _sample_2u12_s07_lines(pn="G1JNY", sn="SGFVN2646836208"):
    lines = [
        f"2026-11-11 12:40:59|DEBUG   |MainThread  |avocado.test|parameters.py  |0143|PARAMS (key=pn, path=*, default=) => '{pn}'",
        f"2026-11-11 12:41:02|INFO    |MainThread  |ctp.pcd.pcd_unitconfig|pcd_unitconfig.py|0081|Initializing PCD Object - {pn} (pfru)",
        # Earlier midplane snapshot (must be superseded by the latest snapshot before VPD 18)
        "2026-11-11 12:41:03|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD structure    : 0x00",
        "2026-11-11 12:41:03|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD CRC          : 0x00000000",
        "2026-11-11 12:41:03|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane CPLD             : 0x00",
        # Latest midplane snapshot right before VPD 18
        "2026-11-11 12:41:08|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD structure    : 0x13",
        "2026-11-11 12:41:08|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD CRC          : 0x3DA9FD61",
        "2026-11-11 12:41:08|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane CPLD             : 0x21",
    ]
    lines.extend(_build_vpd18_dump_lines(pn=pn, sn=sn))
    lines.extend(_build_cust_vpd_table_lines(vpd_id=18, pn=pn, sn=sn))
    lines.extend(_build_cust_vpd_table_lines(vpd_id=19, pn=pn, sn=sn))
    return lines


def _write_synthetic_2u12_unit(root_dir, pn="G1JNY", sn="SGFVN2646836208", *, folder_name=None):
    if folder_name is None:
        folder_name = f"jbod_cto_test_uut0_{pn}_{sn}_20261111-123445"
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-11-11T12.37-b46328f"
    step07 = job_dir / "test-results" / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"

    _write_text(
        unit_dir / f"{folder_name}.log",
        f"2026-11-11 12:34:45| SUM | UUT Part number entered is valid - {pn}\n"
        "2026-11-11 12:34:46| SUM | Local start time: 2026-11-11 12:34:45\n"
        "2026-11-11 12:45:00| SUM | Local end time: 2026-11-11 12:45:00\n"
        "2026-11-11 12:45:00| SUM | Test duration: 0 days 0 hours 10 minutes 15 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116194\nSERIAL_NUMBER:\n- {sn}\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(job_dir / "results.json", '{"time": 615.0, "pass": 9, "failures": 0, "errors": 0, "skip": 0, "total": 9}')
    _write_text(step07 / "debug.log", "\n".join(_sample_2u12_s07_lines(pn=pn, sn=sn)) + "\n")
    return unit_dir, step07 / "debug.log"


class DellChassis2u12Test(unittest.TestCase):
    def test_pn_detection_and_non_collision(self):
        with patch.object(chas_2u12, "find_step_dir", side_effect=FileNotFoundError):
            for pn in ("G1JNY", "WTK5R", "0G1JNY", "0WTK5R", "DH-G1JNY", "DH-WTK5R"):
                self.assertTrue(chas_2u12.check_is_chassis_2u12(None, "custom_run", pn), msg=pn)
            self.assertEqual(
                chas_2u12.detect_chassis_2u12_pn(None, "jbod_cto_test_uut0_G1JNY_SGFVN2646836208_20261111-123445"),
                "G1JNY",
            )
            self.assertEqual(
                chas_2u12.detect_chassis_2u12_pn(None, "jbod_cto_test_uut0_WTK5R_SGFVN2646836208_20261111-123445"),
                "WTK5R",
            )

            for other_pkg, other_pn in (
                ("jbod_cto_test_uut0_NP0W0_SGFVN2632836201_20260808-164852", "NP0W0"),
                ("jbod_cto_test_uut0_J2PTD_SGFVN26318361A6_20260729-111007", "J2PTD"),
                ("chassis_generic_test_uut0_TYNP0_SGFVN26468361A2_20261110-220121", "TYNP0"),
                ("jbod_cto_test_uut0_W47DG_SGFVN26418364D7_20261008-124933", "W47DG"),
                ("jbod_cto_test_uut0_7PNTN_SGFVN26468364CA_20261113-100115", "7PNTN"),
                ("jbod_cto_test_uut0_F8JVR_SGFVN26468364CA_20261113-100115", "F8JVR"),
                ("jbod_cto_test_uut0_11JVX_FTV0998648G00AH_20261126-082507", "11JVX"),
                ("rbod_fin2_test_uut0_RPC73_SAFVN2628836122_20260717-053125", "RPC73"),
                ("rbod_fin2_test_uut0_S1H41-62001_1VAD4ZB004_20261106-170516", "S1H41-62001"),
            ):
                self.assertFalse(chas_2u12.check_is_chassis_2u12(None, other_pkg, other_pn), msg=other_pn)

        # Fallback detects PCD from debug.log only when folder/metadata PN is blank
        with _long_temp_dir() as tmp:
            unit_dir, _ = _write_synthetic_2u12_unit(tmp, pn="G1JNY", folder_name="renamed_2u_run")
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(chas_2u12.check_is_chassis_2u12(tr_dir, "renamed_2u_run", ""))
            self.assertFalse(chas_2u12.check_is_chassis_2u12(tr_dir, "renamed_2u_run", "NP0W0"))

    def test_extract_layout_last_midplane_and_excludes_vpd19(self):
        with _long_temp_dir() as tmp:
            for pn in ("G1JNY", "WTK5R"):
                unit_dir, vpd_log = _write_synthetic_2u12_unit(tmp, pn=pn)
                tr_dir = app.find_test_results_dir(str(unit_dir))
                lines, src_path = chas_2u12.extract_chassis_2u12_logs(tr_dir, "SGFVN2646836208")
                self.assertEqual(os.path.normpath(src_path), os.path.normpath(str(vpd_log)))

                text = "".join(lines)
                self.assertEqual(lines[0], "|0250|Midplane VPD structure    : 0x13\n")
                self.assertEqual(lines[1], "|0250|Midplane VPD CRC          : 0x3DA9FD61\n")
                self.assertEqual(lines[2], "|0250|Midplane CPLD             : 0x21\n")
                self.assertNotIn("0x3DA9FD61" and "0x00000000", text)
                self.assertNotIn("0x00000000", text)
                self.assertEqual(lines[3], "\n")
                self.assertTrue(lines[4].startswith("|0608|VPD 18 (1) - Midplane Customer A"))
                self.assertTrue(lines[19].startswith("|0509|00d0:"))
                self.assertEqual(lines[20], "\n")
                self.assertTrue(lines[21].startswith("|0509|0340:"))
                self.assertTrue(lines[27].startswith("|0509|03a0:"))
                self.assertEqual(lines[28], "\n")
                self.assertTrue(lines[29].startswith("|3898|Checking chassis customer VPD (ID = 18) ..."))
                self.assertNotIn("ID = 19", text)
                self.assertTrue(lines[-2].startswith("|4021|-----"))
                self.assertEqual(lines[-1], "\n")

    def test_end_to_end_folder_and_zip_preserve_trailing_crlf_and_golden(self):
        with _long_temp_dir() as tmp:
            unit_dir, _ = _write_synthetic_2u12_unit(tmp, pn="WTK5R", sn="SGFVN2646836208")
            zip_path = Path(tmp) / "jbod_cto_test_uut0_WTK5R_SGFVN2646836208_20261111-123445.zip"
            with zipfile.ZipFile(app.to_long_path(str(zip_path)), "w") as zf:
                for root, _, files in os.walk(app.to_long_path(str(unit_dir))):
                    for fn in files:
                        full_f = Path(app.from_long_path(root)) / fn
                        arcname = os.path.join(unit_dir.name, str(full_f.relative_to(unit_dir)))
                        zf.write(app.to_long_path(str(full_f)), arcname)

            out_dir = Path(tmp) / "out_dir"
            res_dir = app.process_single_extraction(str(unit_dir), "SGFVN2646836208", str(out_dir), quiet=True)
            self.assertEqual(res_dir["unit_type"], "Chas 2U12")
            self.assertEqual(res_dir["controller"], "-")
            self.assertEqual(res_dir["warnings"], [])

            self.assertTrue(res_dir["out_dir"].endswith("WTK5R_SGFVN2646836208"))
            fw_vpd_dir = Path(res_dir["out_dir"]) / "SGFVN2646836208.txt"
            self.assertTrue(fw_vpd_dir.is_file())
            self.assertFalse((Path(res_dir["out_dir"]) / "FW_VPD.txt").exists())

            raw_bytes = fw_vpd_dir.read_bytes()
            self.assertTrue(raw_bytes.endswith(b"-----------------------------------------------------------------------------\r\n\r\n"))

            out_zip = Path(tmp) / "out_zip"
            res_zip = app.process_single_extraction(str(zip_path), "SGFVN2646836208", str(out_zip), quiet=True)
            self.assertTrue(res_zip["out_dir"].endswith("WTK5R_SGFVN2646836208"))
            fw_vpd_zip = Path(res_zip["out_dir"]) / "SGFVN2646836208.txt"
            self.assertEqual(fw_vpd_zip.read_bytes(), raw_bytes)

            golden_dir = Path(tmp) / "golden"
            golden_dir.mkdir(parents=True, exist_ok=True)
            (golden_dir / "FW_VPD.txt").write_bytes(raw_bytes)
            ok, diffs = app.compare_with_golden_sample(res_zip["out_dir"], str(golden_dir))
            self.assertTrue(ok, msg=diffs)

    def test_fail_before_write_on_wrong_sn_or_missing_sections(self):
        with _long_temp_dir() as tmp:
            unit_dir, _ = _write_synthetic_2u12_unit(tmp, pn="G1JNY", sn="SGFVN2646836208")
            bad_out = Path(tmp) / "bad_sn_out"
            with self.assertRaises(ValueError):
                app.process_single_extraction(str(unit_dir), "SGFVN9999999999", str(bad_out), quiet=True)
            self.assertFalse((bad_out / "G1JNY_SGFVN9999999999").exists())
            self.assertFalse((bad_out / "SGFVN9999999999").exists())

            base_clean = [l.rstrip("\r\n") for l in app.clean_log_lines(str(
                unit_dir / "job-2026-11-11T12.37-b46328f" / "test-results"
                / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630" / "debug.log"
            ))]
            no_cpld = [l for l in base_clean if "Midplane CPLD" not in l]
            with self.assertRaises(ValueError):
                chas_2u12.extract_chassis_2u12_vpd(no_cpld, "SGFVN2646836208")

            no_00d0 = [l for l in base_clean if "|0509|00d0:" not in l]
            with self.assertRaises(ValueError):
                chas_2u12.extract_chassis_2u12_vpd(no_00d0, "SGFVN2646836208")

            no_03a0 = [l for l in base_clean if "|0509|03a0:" not in l]
            with self.assertRaises(ValueError):
                chas_2u12.extract_chassis_2u12_vpd(no_03a0, "SGFVN2646836208")

            trunc_fru = base_clean[:next(i for i, l in enumerate(base_clean) if "name: fru_description" in l) + 2]
            with self.assertRaises(ValueError):
                chas_2u12.extract_chassis_2u12_vpd(trunc_fru, "SGFVN2646836208")

    def test_legacy_np0w0_still_routes_to_chassis_sn_txt(self):
        with _long_temp_dir() as tmp:
            unit_dir = Path(tmp) / "jbod_cto_test_uut0_NP0W0_SGFVN2632836201_20260808-164852"
            step07 = unit_dir / "test-results" / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"
            legacy_lines = [
                "|0250|Midplane VPD structure    : 0x13",
                "|0250|Midplane VPD CRC          : 0x11223344",
                "|0250|Midplane CPLD             : 0x20",
                "|0608|VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
                "|0609|Header: VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
            ] + [f"|0509|{off:04x}: " + "00 " * 16 + " ................" for off in range(0, 0xB0, 0x10)] + [
                "|0509|0360: 41 53 53 59 00 00 00 00 00 00 00 00 00 00 00 00  ASSY............",
                "|0509|0370: 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00  ................",
                "|3887|Checking chassis customer VPD (ID = 18) ...",
                "|3897|name: fru_description, size: 64, want: ASSY, type: Ascii",
                "|3987|result: match",
                "|4004|-----------------------------------------------------------------------------",
            ]
            _write_text(step07 / "debug.log", "\n".join(legacy_lines) + "\n")
            out_dir = Path(tmp) / "out"
            res = app.process_single_extraction(str(unit_dir), "SGFVN2632836201", str(out_dir), quiet=True)
            self.assertEqual(res["unit_type"], "Chassis")
            self.assertTrue(res["out_dir"].endswith("NP0W0_SGFVN2632836201"))
            self.assertTrue((Path(res["out_dir"]) / "SGFVN2632836201.txt").is_file())
            self.assertFalse((Path(res["out_dir"]) / "FW_VPD.txt").exists())


if __name__ == "__main__":
    unittest.main()
