import contextlib
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import extract_mfg_logs as app
from module import extract_chassis_2u12 as chas_2u


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="2u24_test_")
    try:
        yield tmp
    finally:
        shutil.rmtree(app.to_long_path(tmp), ignore_errors=True)


def _write_text(path_obj, text):
    long_p = app.to_long_path(str(path_obj))
    os.makedirs(os.path.dirname(long_p), exist_ok=True)
    with open(long_p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _build_vpd18_dump_lines(pn="TYNP0", sn="SGFVN2646836282", csn="VN0TYNP07FVSG6B90004A00", desc="ASSY,CHAS,RKMNT,2U24NPCM"):
    """Build synthetic |0608|/|0609|/|0509|0000..03f0 VPD 18 Midplane Customer A dump."""
    buf = bytearray([0xFF] * 0x400)
    buf[0:8] = bytes.fromhex("0201bc305b200000")
    buf[8:40] = pn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[40:72] = sn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[72:88] = b"B".ljust(16, b"\x00")
    buf[88:120] = pn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[120:152] = csn.encode("ascii").ljust(32, b"\x00")[:32]
    buf[152:168] = b"A00".ljust(16, b"\x00")
    buf[168:172] = bytes.fromhex("fcc4d612")
    for off in range(0x300, 0x3A0):
        buf[off] = 0x00
    buf[0x360:0x3A0] = desc.encode("ascii").ljust(64, b"\x00")[:64]

    lines = [
        "2026-11-11 15:01:28|INFO    |MainThread  |ctp.gem.gemcli|gemcli.py      |0608|VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
        "2026-11-11 15:01:28|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0609|Header: VPD 18 (1) - Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
    ]
    for off in range(0x0000, 0x0400, 0x10):
        chunk = buf[off : off + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in chunk)
        lines.append(
            f"2026-11-11 15:01:28|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0509|{off:04x}: {hex_part}  {asc}"
        )
    return lines


def _build_cust_vpd_table_lines(vpd_id=18, pn="TYNP0", sn="SGFVN2646836282", desc="ASSY,CHAS,RKMNT,2U24NPCM"):
    sep = "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4021|-----------------------------------------------------------------------------"
    pn_hex = " ".join(f"{b:02x}" for b in pn.encode("ascii").ljust(32, b"\x00")[:32])
    sn_hex = " ".join(f"{b:02x}" for b in sn.encode("ascii").ljust(32, b"\x00")[:32])
    desc_hex = " ".join(f"{b:02x}" for b in desc.encode("ascii").ljust(64, b"\x00")[:64])

    return [
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3898|Checking chassis customer VPD (ID = {vpd_id}) ...",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3899|Name                Offset  Value",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3900|-----------------------------------------------------------------------------",
        "2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: FRUID Ver, size: 2, want: 02 01, type: Hex",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|FRUID Ver           0x0000  02 01",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        f"2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: part_number, size: 32, want: {pn}, type: Ascii",
        f"2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |1529|Converted {pn} to {pn_hex}",
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|Seagate PN          0x0008  {pn_hex}",
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{pn}]",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        "2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: serial_number, size: 32, want: RENDER:FRU-SN, type: Ascii",
        f"2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |1529|Converted {sn} to {sn_hex}",
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|Seagate SN          0x0028  {sn_hex}",
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{sn}]",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
        f"2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3908|name: fru_description, size: 64, want: {desc}, type: Ascii",
        f"2026-11-11 15:01:29|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |1529|Converted {desc} to {desc_hex}",
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3998|FRU Description     0x0360  {desc_hex}",
        f"2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4001|                      got:  [{desc}]",
        "2026-11-11 15:01:29|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |4004|result: match",
        sep,
    ]


def _sample_2u24_s07_lines(pn="TYNP0", sn="SGFVN2646836282"):
    lines = [
        f"2026-11-11 15:01:18|DEBUG   |MainThread  |avocado.test|parameters.py  |0143|PARAMS (key=pn, path=*, default=) => '{pn}'",
        f"2026-11-11 15:01:20|INFO    |MainThread  |ctp.pcd.pcd_unitconfig|pcd_unitconfig.py|0081|Initializing PCD Object - {pn} (pfru)",
        "2026-11-11 15:01:21|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD structure    : 0x00",
        "2026-11-11 15:01:21|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD CRC          : 0x00000000",
        "2026-11-11 15:01:21|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane CPLD             : 0x00",
        "2026-11-11 15:01:27|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD structure    : 0x13",
        "2026-11-11 15:01:27|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane VPD CRC          : 0xC4154C1A",
        "2026-11-11 15:01:27|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Midplane CPLD             : 0x21",
    ]
    lines.extend(_build_vpd18_dump_lines(pn=pn, sn=sn))
    lines.extend(_build_cust_vpd_table_lines(vpd_id=18, pn=pn, sn=sn))
    lines.extend(_build_cust_vpd_table_lines(vpd_id=19, pn=pn, sn=sn))
    return lines


def _write_synthetic_2u24_unit(root_dir, pn="TYNP0", sn="SGFVN2646836282", *, folder_name=None):
    if folder_name is None:
        folder_name = f"jbod_cto_test_uut0_{pn}_{sn}_20261111-145548"
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-11-11T14.58-d4e5f6a"
    step07 = job_dir / "test-results" / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"

    _write_text(
        unit_dir / f"{folder_name}.log",
        f"2026-11-11 14:55:48| SUM | UUT Part number entered is valid - {pn}\n"
        "2026-11-11 14:55:49| SUM | Local start time: 2026-11-11 14:55:48\n"
        "2026-11-11 15:06:10| SUM | Local end time: 2026-11-11 15:06:10\n"
        "2026-11-11 15:06:10| SUM | Test duration: 0 days 0 hours 10 minutes 22 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116192\nSERIAL_NUMBER:\n- {sn}\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(job_dir / "results.json", '{"time": 622.0, "pass": 9, "failures": 0, "errors": 0, "skip": 0, "total": 9}')
    _write_text(step07 / "debug.log", "\n".join(_sample_2u24_s07_lines(pn=pn, sn=sn)) + "\n")
    return unit_dir, step07 / "debug.log"


class DellChassis2u24Test(unittest.TestCase):
    def test_pn_detection_and_non_collision(self):
        with patch.object(chas_2u, "find_step_dir", side_effect=FileNotFoundError):
            for pn in ("TYNP0", "W7DDK", "0TYNP0", "0W7DDK", "DH-TYNP0", "DH-W7DDK"):
                self.assertTrue(chas_2u.check_is_chassis_2u24(None, "custom_run", pn), msg=pn)
                self.assertFalse(chas_2u.check_is_chassis_2u12(None, "custom_run", pn), msg=pn)
            self.assertEqual(
                chas_2u.detect_chassis_2u24_pn(None, "jbod_cto_test_uut0_TYNP0_SGFVN2646836282_20261111-145548"),
                "TYNP0",
            )
            self.assertEqual(
                chas_2u.detect_chassis_2u24_pn(None, "jbod_cto_test_uut0_W7DDK_SGFVN2646836282_20261111-145548"),
                "W7DDK",
            )

            for other_pkg, other_pn in (
                ("jbod_cto_test_uut0_G1JNY_SGFVN2646836208_20261111-123445", "G1JNY"),
                ("jbod_cto_test_uut0_WTK5R_SGFVN2646836208_20261111-123445", "WTK5R"),
                ("jbod_cto_test_uut0_NP0W0_SGFVN2632836201_20260808-164852", "NP0W0"),
                ("jbod_cto_test_uut0_J2PTD_SGFVN26318361A6_20260729-111007", "J2PTD"),
                ("jbod_cto_test_uut0_W47DG_SGFVN26418364D7_20261008-124933", "W47DG"),
                ("jbod_cto_test_uut0_7PNTN_SGFVN26468364CA_20261113-100115", "7PNTN"),
                ("jbod_cto_test_uut0_F8JVR_SGFVN26468364CA_20261113-100115", "F8JVR"),
                ("jbod_cto_test_uut0_11JVX_FTV0998648G00AH_20261126-082507", "11JVX"),
                ("jbod_cto_test_uut0_6GHWJ_SAFVN26468368F2_SAFVN26468368F9", "6GHWJ"),
                ("jbod_cto_test_uut0_XR0PC_SAFVN26478368EC_SAFVN26478368EA", "XR0PC"),
                ("jbod_cto_test_uut0_RPC73_SAFVN26468368F7_SAFVN26468368F5", "RPC73"),
            ):
                self.assertFalse(chas_2u.check_is_chassis_2u24(None, other_pkg, other_pn), msg=other_pn)

        with _long_temp_dir() as tmp:
            unit_dir, _ = _write_synthetic_2u24_unit(tmp, pn="TYNP0", folder_name="renamed_2u_run")
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(chas_2u.check_is_chassis_2u24(tr_dir, "renamed_2u_run", ""))
            self.assertFalse(chas_2u.check_is_chassis_2u24(tr_dir, "renamed_2u_run", "NP0W0"))
            self.assertFalse(chas_2u.check_is_chassis_2u24(tr_dir, "renamed_2u_run", "G1JNY"))

    def test_extract_layout_offsets_last_midplane_and_excludes_vpd19(self):
        with _long_temp_dir() as tmp:
            for pn in ("TYNP0", "W7DDK"):
                unit_dir, vpd_log = _write_synthetic_2u24_unit(tmp, pn=pn)
                tr_dir = app.find_test_results_dir(str(unit_dir))
                lines, src_path = chas_2u.extract_chassis_2u24_logs(tr_dir, "SGFVN2646836282")
                self.assertEqual(os.path.normpath(src_path), os.path.normpath(str(vpd_log)))

                text = "".join(lines)
                self.assertEqual(lines[0], "|0250|Midplane VPD structure    : 0x13\n")
                self.assertEqual(lines[1], "|0250|Midplane VPD CRC          : 0xC4154C1A\n")
                self.assertEqual(lines[2], "|0250|Midplane CPLD             : 0x21\n")
                self.assertNotIn("0x00000000", text)
                self.assertEqual(lines[3], "\n")
                self.assertTrue(lines[4].startswith("|0608|VPD 18 (1) - Midplane Customer A"))
                self.assertTrue(lines[20].startswith("|0509|00e0:"))
                self.assertEqual(lines[21], "\n")
                self.assertTrue(lines[22].startswith("|0509|0360:"))
                self.assertTrue(lines[25].startswith("|0509|0390:"))
                self.assertEqual(lines[26], "\n")
                self.assertTrue(lines[27].startswith("|3898|Checking chassis customer VPD (ID = 18) ..."))
                self.assertNotIn("0340:", text)
                self.assertNotIn("03a0:", text)
                self.assertNotIn("ID = 19", text)
                self.assertTrue(lines[-1].startswith("|4021|-----"))

    def test_end_to_end_folder_and_zip_output_sn_txt_and_golden(self):
        with _long_temp_dir() as tmp:
            unit_dir, _ = _write_synthetic_2u24_unit(tmp, pn="W7DDK", sn="SGFVN2646836282")
            zip_path = Path(tmp) / "jbod_cto_test_uut0_W7DDK_SGFVN2646836282_20261111-145548.zip"
            with zipfile.ZipFile(app.to_long_path(str(zip_path)), "w") as zf:
                for root, _, files in os.walk(app.to_long_path(str(unit_dir))):
                    for fn in files:
                        full_f = Path(app.from_long_path(root)) / fn
                        arcname = os.path.join(unit_dir.name, str(full_f.relative_to(unit_dir)))
                        zf.write(app.to_long_path(str(full_f)), arcname)

            res_dir = app.process_single_extraction(str(unit_dir), "SGFVN2646836282", str(Path(tmp) / "out_dir"), quiet=True)
            self.assertEqual(res_dir["unit_type"], "Chas 2U24")
            self.assertEqual(res_dir["controller"], "-")
            self.assertEqual(res_dir["warnings"], [])

            sn_file = Path(res_dir["out_dir"]) / "SGFVN2646836282.txt"
            self.assertTrue(sn_file.is_file())
            self.assertFalse((Path(res_dir["out_dir"]) / "FW_VPD.txt").exists())

            raw_bytes = sn_file.read_bytes()
            self.assertFalse(raw_bytes.endswith(b"\r\n"))

            res_zip = app.process_single_extraction(str(zip_path), "SGFVN2646836282", str(Path(tmp) / "out_zip"), quiet=True)
            self.assertEqual((Path(res_zip["out_dir"]) / "SGFVN2646836282.txt").read_bytes(), raw_bytes)

            golden_dir = Path(tmp) / "golden"
            golden_dir.mkdir(parents=True, exist_ok=True)
            (golden_dir / "SGFVN2646836282.txt").write_bytes(raw_bytes)
            ok, diffs = app.compare_with_golden_sample(res_zip["out_dir"], str(golden_dir))
            self.assertTrue(ok, msg=diffs)

    def test_fail_before_write_on_wrong_sn_or_missing_sections(self):
        with _long_temp_dir() as tmp:
            unit_dir, s7_path = _write_synthetic_2u24_unit(tmp, pn="TYNP0", sn="SGFVN2646836282")
            bad_out = Path(tmp) / "bad_sn_out"
            with self.assertRaises(ValueError):
                app.process_single_extraction(str(unit_dir), "SGFVN9999999999", str(bad_out), quiet=True)
            self.assertFalse((bad_out / "TYNP0_SGFVN9999999999").exists())
            self.assertFalse((bad_out / "SGFVN9999999999").exists())

            base_clean = [l.rstrip("\r\n") for l in app.clean_log_lines(str(s7_path))]
            with self.assertRaises(ValueError):
                chas_2u.extract_chassis_2u24_vpd([l for l in base_clean if "|0509|00e0:" not in l], "SGFVN2646836282")
            with self.assertRaises(ValueError):
                chas_2u.extract_chassis_2u24_vpd([l for l in base_clean if "|0509|0390:" not in l], "SGFVN2646836282")
            trunc_fru = base_clean[:next(i for i, l in enumerate(base_clean) if "name: fru_description" in l) + 2]
            with self.assertRaises(ValueError):
                chas_2u.extract_chassis_2u24_vpd(trunc_fru, "SGFVN2646836282")


if __name__ == "__main__":
    unittest.main()
