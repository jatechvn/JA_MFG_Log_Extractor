import contextlib
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import extract_mfg_logs as app
from module import extract_fan_5u as fan_5u

_SAMPLE_SNS = (
    "FTV0998648G00AJ",
    "FTV0998648G00AL",
    "FTV0998648G00AM",
    "FTV0998648G00AG",
    "FTV0998648G00AH",
)


@contextlib.contextmanager
def _long_temp_dir():
    tmp = tempfile.mkdtemp(prefix="fan5u_test_")
    try:
        yield tmp
    finally:
        shutil.rmtree(app.to_long_path(tmp), ignore_errors=True)


def _write_text(path_obj, text):
    long_p = app.to_long_path(str(path_obj))
    os.makedirs(os.path.dirname(long_p), exist_ok=True)
    with open(long_p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _build_fan_vpd_256(fan_sn):
    """Build 256 bytes of Fan Controller VPD with `fan_sn` spanning offsets 0x004a..0x0058."""
    buf = bytearray([0xFF] * 256)
    prefix = bytes.fromhex(
        "0101000004000ded010347454d560500"
        "0100000000000001c100000000000005"
        "010900c85345414741544520d055442d"
        "46414e2d473220202020202020ca3039"
        "39383634382d303300cf"
    )
    buf[: len(prefix)] = prefix
    sn_bytes = fan_sn.encode("ascii")
    buf[len(prefix) : len(prefix) + len(sn_bytes)] = sn_bytes
    buf[len(prefix) + len(sn_bytes) : len(prefix) + len(sn_bytes) + 2] = b"\x00\x00"
    return bytes(buf)


def _format_vpd_block_72col(vpd_id, fan_num, raw_256, *, addr_hex=None):
    """Return 17 exact Step 06 lines (with `| right column` after char 72)."""
    addr = addr_hex or f"{0x21 + fan_num:02x}"
    hdr = f"VPD {vpd_id} (0) - Fan Controller VPD {fan_num} - (bus=32 addr={addr}h off=0 size=256)   | right hdr"
    lines = [hdr]
    for off in range(0, 0x100, 0x10):
        chunk = raw_256[off : off + 16]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 0x20 <= b <= 0x7E else "." for b in chunk)
        left72 = f"{off:04x}: {hex_part}  {asc} "
        assert len(left72) == 72
        lines.append(f"{left72}| right {off:04x}")
    return lines


def _sample_s06_lines(sns=_SAMPLE_SNS):
    """Create scrambled Step 06 Fan Controller VPD 122..126 blocks matching real logs."""
    order = (2, 3, 4, 0, 1)  # VPD 124, 125, 126, 122, 123
    lines = []
    for fan_idx in order:
        vpd_id = 122 + fan_idx
        fan_num = fan_idx + 1
        lines.extend(_format_vpd_block_72col(vpd_id, fan_num, _build_fan_vpd_256(sns[fan_idx])))
    return lines


def _sample_s07_lines(sns=_SAMPLE_SNS):
    """Create realistic Step 07 debug.log lines with PCD init, FW snapshots, and SN checks."""
    lines = [
        "2026-11-26 08:33:44|DEBUG   |MainThread  |avocado.test|parameters.py  |0143|PARAMS (key=pn, path=*, default=) => '11JVX'",
        "2026-11-26 08:33:50|INFO    |MainThread  |ctp.pcd.pcd_unitconfig|pcd_unitconfig.py|0081|Initializing PCD Object - 11JVX (pfru)",
    ]
    fw_rows = [
        f"2026-11-26 08:33:51|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Fan Controller {i} {kind} : {'0x636B4986' if kind == 'config' else '01.10'}"
        if kind == "config"
        else f"2026-11-26 08:33:51|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Fan Controller {i} {kind} : 01.10"
        for i in range(5)
        for kind in ("config", "deviceFW")
    ]
    # Note padding matches real logs: 'config   : ' / 'deviceFW : '
    fw_rows = []
    for i in range(5):
        fw_rows.append(f"2026-11-26 08:33:51|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Fan Controller {i} config   : 0x636B4986")
        fw_rows.append(f"2026-11-26 08:33:51|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |0250|Fan Controller {i} deviceFW : 01.10")

    for fan_idx in (2, 3, 4, 0, 1):
        lines.extend(fw_rows)
        lines.extend([
            f"2026-11-26 08:33:52|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3296|Start checking fan{fan_idx} vendor VPD",
            f"2026-11-26 08:33:52|DEBUG   |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3527|Changed want: {sns[fan_idx]}",
            f"2026-11-26 08:33:52|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3678|vpd_type 4: [{sns[fan_idx]}]      ; want: [{sns[fan_idx]}] -> match",
            f"2026-11-26 08:33:52|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |3744|VPD validation passed for component fan{fan_idx}",
        ])
    return lines


def _write_synthetic_11jvx_unit(root_dir, sns=_SAMPLE_SNS, *, folder_name=None):
    if folder_name is None:
        folder_name = "jbod_cto_test_uut0_11JVX_" + "_".join(sns) + "_20261126-082507"
    unit_dir = Path(root_dir) / folder_name
    job_dir = unit_dir / "job-2026-11-26T15.28-9b97d6e"
    tr_dir = job_dir / "test-results"
    step06 = tr_dir / "06-_CTP_testcases_mfg-test_write_vpd.py_write_vpd.test_write_vpd_-e630"
    step07 = tr_dir / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630"

    _write_text(
        unit_dir / f"{folder_name}.log",
        "2026-11-26 08:25:07| SUM | UUT Part number entered is valid - 11JVX\n"
        "2026-11-26 08:25:10| SUM | Local start time: 2026-11-26 08:25:07\n"
        "2026-11-26 08:39:24| SUM | Local end time: 2026-11-26 08:39:24\n"
        "2026-11-26 08:39:24| SUM | Test duration: 0 days 0 hours 14 minutes 17 seconds\n",
    )
    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116194\nSERIAL_NUMBER:\n- {sns[0]}\n- {sns[1]}\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(job_dir / "results.json", '{"time": 857.0, "pass": 12, "failures": 0, "errors": 0, "skip": 0, "total": 12}')
    _write_text(step06 / "debug.log", "\n".join(_sample_s06_lines(sns)) + "\n")
    _write_text(step07 / "debug.log", "\n".join(_sample_s07_lines(sns)) + "\n")
    return unit_dir, step06 / "debug.log", step07 / "debug.log"


class DellFan5u11jvxTest(unittest.TestCase):
    def test_pn_and_five_sn_detection_without_matching_chassis(self):
        pkg = "jbod_cto_test_uut0_11JVX_" + "_".join(_SAMPLE_SNS) + "_20261126-082507"
        self.assertEqual(app.get_log_package_pn(pkg), "11JVX")
        self.assertEqual(app.detect_sns_from_folder(pkg), list(_SAMPLE_SNS))
        self.assertEqual(app.detect_sns_from_folder(pkg + ".zip"), list(_SAMPLE_SNS))

        with patch.object(fan_5u, "find_step_dir", side_effect=FileNotFoundError):
            self.assertTrue(fan_5u.check_is_fan_5u_11jvx(None, pkg))
            self.assertTrue(fan_5u.check_is_fan_5u_11jvx(None, "renamed", "DH-11JVX"))
            self.assertFalse(fan_5u.check_is_fan_5u_11jvx(None, "jbod_uut0_7PNTN_SGFVN26428364DE", "7PNTN"))
            self.assertFalse(fan_5u.check_is_fan_5u_11jvx(None, "jbod_uut0_W47DG_SGFVN26418364D7", "W47DG"))
            self.assertFalse(fan_5u.check_is_fan_5u_11jvx(None, "jbod_uut0_F8JVR_SGFVN26468364CA", "F8JVR"))
            self.assertFalse(fan_5u.check_is_fan_5u_11jvx(None, "rbod_uut0_P61070-001_1VAD4YB007", "P61070-001"))

        # Renamed folder still detected from Step 07 PCD line
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_11jvx_unit(tmp, folder_name="renamed_5U_Dell_run")
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(fan_5u.check_is_fan_5u_11jvx(tr_dir, "renamed_5U_Dell_run", ""))

    def test_fw_lines_extraction_and_error_guards(self):
        s07_lines = _sample_s07_lines()
        fw = fan_5u.extract_fan_5u_fw_lines(s07_lines, target_fan_idx=4)
        self.assertEqual(len(fw), 10)
        self.assertEqual(fw[0], "|0250|Fan Controller 0 config   : 0x636B4986")
        self.assertEqual(fw[-1], "|0250|Fan Controller 4 deviceFW : 01.10")

        missing_fw = [l for l in s07_lines if "Fan Controller 4 deviceFW" not in l]
        with self.assertRaisesRegex(ValueError, "missing or incomplete Fan Controller FW block"):
            fan_5u.extract_fan_5u_fw_lines(missing_fw)

        with self.assertRaisesRegex(ValueError, "conflicting Fan Controller 0 config"):
            fan_5u.extract_fan_5u_fw_lines([
                "2026|DEBUG|0250|Fan Controller 0 config   : 0x636B4986",
                "2026|DEBUG|0250|Fan Controller 0 config   : 0x99999999",
            ])

    def test_vpd_block_extraction_exact_72col_and_step07_validation(self):
        s06_lines = _sample_s06_lines()
        s07_lines = _sample_s07_lines()

        fan_idx, vpd_id, block = fan_5u.extract_fan_5u_vpd_block(s06_lines, "ftv0998648g00ah")
        self.assertEqual((fan_idx, vpd_id), (4, 126))
        self.assertEqual(len(block), 17)
        self.assertEqual(block[0], "VPD 126 (0) - Fan Controller VPD 5 - (bus=32 addr=26h off=0 size=256)   ")
        self.assertTrue(all(len(row) == 72 and row.endswith(" ") and "|" not in row for row in block))
        self.assertEqual([r[:5] for r in block[1:]], [f"{o:04x}:" for o in range(0, 0x100, 0x10)])
        fan_5u.validate_fan_5u_step07_sn(s07_lines, fan_idx, "FTV0998648G00AH")

        with self.assertRaisesRegex(ValueError, "no Fan Controller VPD"):
            fan_5u.extract_fan_5u_vpd_block(s06_lines, "FTV000000000000")

        with self.assertRaisesRegex(ValueError, "00f0"):
            fan_5u.extract_fan_5u_vpd_block([l for l in s06_lines if not l.startswith("00f0:")], "FTV0998648G00AH")

        # Duplicate SN across two VPD IDs is rejected
        dup_s06 = _sample_s06_lines(("FTV0998648G00AH", *_SAMPLE_SNS[1:]))
        with self.assertRaisesRegex(ValueError, "multiple Fan Controller VPD blocks"):
            fan_5u.extract_fan_5u_vpd_block(dup_s06, "FTV0998648G00AH")

        bad_s07 = [l.replace("FTV0998648G00AH", "FTV_OTHER") for l in s07_lines]
        with self.assertRaisesRegex(ValueError, "contradicts target SN"):
            fan_5u.validate_fan_5u_step07_sn(bad_s07, 4, "FTV0998648G00AH")

    def test_end_to_end_five_fans_zip_batch_and_fail_before_write(self):
        with _long_temp_dir() as tmp:
            # Place under a '5U_Dell' parent folder too, verifying Fan 5U still wins over Chassis 5U!
            dell_parent = Path(tmp) / "5U_Dell"
            unit_dir, _, _ = _write_synthetic_11jvx_unit(dell_parent)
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
            for expected_idx, sn in enumerate(_SAMPLE_SNS):
                res = app.process_single_extraction(str(unit_dir), sn, str(out_dir), quiet=True)
                self.assertEqual(res["unit_type"], "Fan 5U")
                self.assertEqual(res["controller"], f"fan{expected_idx}")
                self.assertEqual(res["warnings"], [])
                report_bytes = (out_dir / f"11JVX_{sn}" / f"{sn}.txt").read_bytes()
                self.assertIn(f"VPD {122 + expected_idx} (0) - Fan Controller VPD {expected_idx + 1}".encode("ascii"), report_bytes)
                self.assertEqual(len(report_bytes.decode("utf-8").split("\r\n")), 28)
                self.assertIn(b"\r\n", report_bytes)
                self.assertFalse(report_bytes.endswith(b"\r\n"))

            res_zip = app.process_single_extraction(str(zip_path), "FTV0998648G00AH", str(out_zip), quiet=True)
            self.assertEqual(res_zip["controller"], "fan4")
            target_dir = out_dir / "11JVX_FTV0998648G00AH"
            b_dir = (target_dir / "FTV0998648G00AH.txt").read_bytes()
            b_zip = (out_zip / "11JVX_FTV0998648G00AH" / "FTV0998648G00AH.txt").read_bytes()
            self.assertEqual(b_dir, b_zip)

            sample_dir = Path(tmp) / "sample"
            shutil.copytree(target_dir, sample_dir)
            matched, _ = app.compare_with_golden_sample(str(target_dir), str(sample_dir))
            self.assertTrue(matched)
            (sample_dir / "FTV0998648G00AH.txt").write_text("tampered\n", encoding="utf-8")
            matched_after, _ = app.compare_with_golden_sample(str(target_dir), str(sample_dir))
            self.assertFalse(matched_after)

            batch_items = app.scan_parent_folder_for_logs(str(dell_parent), default_output_base=str(out_dir))
            self.assertEqual([sn for _, sn, _ in batch_items], list(_SAMPLE_SNS))

        with _long_temp_dir() as tmp_err:
            unit_dir, _, _ = _write_synthetic_11jvx_unit(tmp_err)
            out_err = Path(tmp_err) / "out"
            with self.assertRaisesRegex(ValueError, "no Fan Controller VPD"):
                app.process_single_extraction(str(unit_dir), "FTV999999999999", str(out_err), quiet=True)
            self.assertFalse((out_err / "11JVX_FTV999999999999").exists())
            self.assertFalse((out_err / "FTV999999999999").exists())


if __name__ == "__main__":
    unittest.main()
