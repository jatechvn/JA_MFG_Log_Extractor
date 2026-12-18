import contextlib
import csv
import os
import shutil
import tempfile
import unittest
import uuid
import zipfile
from pathlib import Path

import extract_mfg_logs as app
import module.extract_s1h54 as s1h54

_TS = "2026-12-04 09:38:00|INFO    |MainThread  |mfg_lib.mfg_vpd|mfg_vpd.py     |"
_TS_GEM = "2026-12-04 09:43:00|DEBUG   |MainThread  |ctp.gem.gemcli|gemcli.py      |"


@contextlib.contextmanager
def _long_temp_dir():
    base = Path(tempfile.gettempdir()) / f"s1h54_test_{uuid.uuid4().hex[:8]}"
    base.mkdir(parents=True, exist_ok=True)
    try:
        yield str(base)
    finally:
        shutil.rmtree(app.to_long_path(str(base)), ignore_errors=True)


def _write_text(path, content):
    p = Path(path)
    app.to_long_path(str(p.parent))
    os.makedirs(app.to_long_path(str(p.parent)), exist_ok=True)
    with open(app.to_long_path(str(p)), "w", encoding="utf-8", newline="") as f:
        f.write(content)


def _zip_directory(src_dir, zip_path):
    src = Path(src_dir)
    with zipfile.ZipFile(app.to_long_path(str(zip_path)), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root_p, _, files in os.walk(app.to_long_path(str(src))):
            root_plain = app.from_long_path(root_p)
            for fname in files:
                abs_f = os.path.join(root_p, fname)
                arc = os.path.relpath(os.path.join(root_plain, fname), src)
                zf.write(abs_f, arc)


def _hex_row(offset_int, payload_bytes):
    padded = list(payload_bytes[:16]) + [0x00] * max(0, 16 - len(payload_bytes))
    hex_part = " ".join(f"{b:02x}" for b in padded)
    ascii_part = "".join(chr(b) if 32 <= b <= 126 else "." for b in padded)
    return f"{offset_int:04x}: {hex_part}  {ascii_part}"


def _encode_fixed_ascii(text, size):
    raw = [ord(c) for c in text[:size]]
    return raw + [0x00] * (size - len(raw))


def _make_step06_diff_block(header_left, header_right, rows, sep_map=None):
    sep_map = sep_map or {}
    hdr_l = header_left.ljust(71)
    hdr_r = header_right.ljust(71)
    out = [f"{hdr_l}| {hdr_r}"]
    for off_int, data_l, data_r in rows:
        left_str = _hex_row(off_int, data_l).ljust(72)
        right_str = _hex_row(off_int, data_r).ljust(72)
        sep = sep_map.get(off_int, "|")
        out.append(f"{left_str}{sep} {right_str}")
    return out


def _build_step07_customer_vpd_block(vpd_id, title_suffix, target_sn, oem_pn, desc_lines, extra_high=()):
    sn_16 = _encode_fixed_ascii(target_sn, 16)
    pn_16 = _encode_fixed_ascii(oem_pn, 16)
    low_rows = {
        0x0000: [0x02, 0x01, 0x00, 0x0E, 0x7F, 0x24, 0x00, 0x00] + [0x36, 0x30, 0x2D, 0x30, 0x30, 0x30, 0x30, 0x30],
        0x0010: [0x36, 0x30, 0x33, 0x2D, 0x30, 0x30, 0x2D, 0x30, 0x31] + [0xFF] * 7,
        0x0020: [0xFF] * 8 + list(b"BAFVN263"),
        0x0030: list(b"0836237") + [0xFF] * 9,
        0x0040: [0xFF] * 8 + [0x45] + [0xFF] * 7,
        0x0050: [0xFF] * 8 + pn_16[:8],
        0x0060: pn_16[8:] + [0x00] * 8,
        0x0070: [0x00] * 8 + sn_16[:8],
        0x0080: sn_16[8:] + [0x00] * 8,
        0x0090: [0x00] * 8 + [0x44, 0x4C] + [0x00] * 6,
        0x00A0: [0x00] * 8 + [0xE9, 0x35, 0xC9, 0x9B, 0xFF, 0xFF, 0xFF, 0xFF],
    }
    lines = [
        f"{_TS}0608|VPD {vpd_id} (1) - {title_suffix}",
        f"{_TS}0609|Header: VPD {vpd_id} (1) - {title_suffix}",
    ]
    for off in range(0x0000, 0x00B0, 0x10):
        lines.append(f"{_TS}0509|{_hex_row(off, low_rows[off])}")
    for off in range(0x00B0, 0x0100, 0x10):
        lines.append(f"{_TS}0509|{_hex_row(off, [0xFF] * 16)}")
    for off, payload in extra_high:
        lines.append(f"{_TS}0509|{_hex_row(off, payload)}")
    for off, text_val in desc_lines:
        lines.append(f"{_TS}0509|{_hex_row(off, _encode_fixed_ascii(text_val, 16))}")
    return lines


def _write_synthetic_s1h54_unit(
    root_dir,
    *,
    pn="S1H54-62001",
    sn="1VAD59B008",
    folder_name=None,
    flip_pcm_order=True,
    missing_vpd48_count=False,
    bad_val_sn=None,
):
    pkg = folder_name or f"jbod_cto_test_uut0_{pn}_{sn}_20261204-092528"
    unit_dir = Path(root_dir) / pkg
    job_dir = unit_dir / "job-2026-12-04T16.27-949ddeb"
    tr_dir = job_dir / "test-results"

    _write_text(
        unit_dir / "ctp_log_metadata.yaml",
        f"HOST_NAME: vnmctp116193\nSERIAL_NUMBER:\n- {sn}\nSTART_TIME: 2026-12-04 09:25:28.000000\nTEST_NAME: jbod_cto_test\nTEST_STATUS: COMPLETED\n",
    )
    _write_text(
        job_dir / "job.log",
        "2026-12-04 16:25:05,000 avocado.job| INFO: start\n2026-12-04 16:46:06,000 avocado.job| INFO: end\n",
    )
    _write_text(
        job_dir / "results.json",
        '{"time": 1030.47, "pass": 8, "failures": 0, "errors": 0, "skip": 4, "total": 12}',
    )

    s06_log = tr_dir / "06-_CTP_testcases_mfg-test_write_vpd.py_write_vpd.test_write_vpd_-e630" / "debug.log"
    vpd16_rows = [
        (off, [0x01, off // 16, 0x04, 0x08] + [0x11] * 12, [0x01, off // 16, 0x04, 0x08] + [0x22 if off == 0x0020 else 0x11] * 12)
        for off in range(0x0000, 0x00D0, 0x10)
    ]
    vpd16_block = _make_step06_diff_block(
        "VPD 16 (1) - Midplane A - (bus=1 addr=ach off=0 size=4096)",
        "VPD 16 (1) - Midplane A - (bus=1 addr=ach off=0 size=4096)",
        vpd16_rows,
        sep_map={0x0020: "+"},
    )
    pcm1_rows = [(off, [0x01, off // 16] + _encode_fixed_ascii("PMF1104029P601J", 14), [0x00] * 16) for off in range(0x0000, 0x0080, 0x10)]
    pcm2_rows = [(off, [0x01, off // 16] + _encode_fixed_ascii("PMF1104029P5YVY", 14), [0x00] * 16) for off in range(0x0000, 0x0080, 0x10)]
    vpd40_block = _make_step06_diff_block(
        "VPD 40 (1) - PSMI PCM 1 A - (bus=1 addr=7ch off=0 size=6144)",
        "VPD 40 (1) - PSMI PCM 1 A - (bus=1 addr=7ch off=0 size=6144)",
        pcm1_rows,
    )
    vpd41_block = _make_step06_diff_block(
        "VPD 41 (1) - PSMI PCM 2 A - (bus=1 addr=7eh off=0 size=6144)",
        "VPD 41 (1) - PSMI PCM 2 A - (bus=1 addr=7eh off=0 size=6144)",
        pcm2_rows,
    )
    can1_rows = [(off, [0x01, off // 16] + _encode_fixed_ascii("SASHU264383676C", 14), [0x99] * 16) for off in range(0x0000, 0x0070, 0x10)]
    can2_rows = [(off, [0x01, off // 16] + _encode_fixed_ascii("SASHU264383676A", 14), [0x88] * 16) for off in range(0x0000, 0x0070, 0x10)]
    vpd48_1 = _make_step06_diff_block(
        "VPD 48 (1) - Canister - (bus=3 addr=a0h off=0 size=1024)",
        "VPD 48 (1) - Canister - (bus=3 addr=a0h off=0 size=1024)",
        can1_rows,
        sep_map={0x0020: "+"},
    )
    vpd48_2 = _make_step06_diff_block(
        "VPD 48 (1) - Canister - (bus=3 addr=a0h off=0 size=1024)",
        "VPD 48 (1) - Canister - (bus=3 addr=a0h off=0 size=1024)",
        can2_rows,
        sep_map={0x0020: "+"},
    )
    s06_lines = (
        [f"{_TS_GEM}0143|PARAMS (key=part_number, path=*, default=None) => '{pn}'"]
        + vpd16_block
        + ["note end"]
        + (vpd41_block if flip_pcm_order else vpd40_block)
        + ["mid note"]
        + (vpd40_block if flip_pcm_order else vpd41_block)
        + ["next"]
        + vpd48_1
        + (["only one canister"] if missing_vpd48_count else ["next canister"] + vpd48_2)
    )
    _write_text(s06_log, "\n".join(s06_lines) + "\n")

    s07_log = tr_dir / "07-_CTP_testcases_mfg-test_vpd_validation.py_VpdValidation.test_vpd_validation_-e630" / "debug.log"
    fw_summary = [
        f"{_TS_GEM}0250|Canister firmware         : 6.0.0.54",
        f"{_TS_GEM}0250|Canister firmware date    : Feb 13 2025 22:37:43",
        f"{_TS_GEM}0250|Revision control hash     : 5487b14ab67fc1168b159eba4bc9776010804e44",
        f"{_TS_GEM}0250|Product build type        : sbb_sas",
        f"{_TS_GEM}0250|Canister bootloader       : 2.01",
        f"{_TS_GEM}0250|Canister config CRC       : 0x433B91D7",
        f"{_TS_GEM}0250|Canister VPD structure    : 0x06",
        f"{_TS_GEM}0250|Canister VPD CRC          : 0xF2B94DF8",
        f"{_TS_GEM}0250|Canister CPLD             : 0x20.00",
        f"{_TS_GEM}0250|Canister Power CPLD       : Not present",
        f"{_TS_GEM}0250|Canister chip             : 0x80540002",
        f"{_TS_GEM}0250|Canister SDK              : 4.08.04-B86",
        f"{_TS_GEM}0250|Midplane VPD structure    : 0x13",
        f"{_TS_GEM}0250|Midplane VPD CRC          : 0x22E0DE83",
        f"{_TS_GEM}0250|Midplane CPLD             : 0x21",
        f"{_TS_GEM}0250|PCM 1 firmware            : 3.03|2.02",
        f"{_TS_GEM}0250|PCM 2 firmware            : 3.03|2.02",
        f"{_TS_GEM}0250|PCM 1 VPD structure       : 0x05",
        f"{_TS_GEM}0250|PCM 2 VPD structure       : 0x05",
        f"{_TS_GEM}0250|PCM 1 VPD CRC             : 0x4D503DD4",
        f"{_TS_GEM}0250|PCM 2 VPD CRC             : 0x4D503DD4",
        f"{_TS_GEM}0250|Battery 1 firmware        : Not present",
        f"{_TS_GEM}0250|Battery 2 firmware        : Not present",
    ]
    mid_high = [
        (0x0300, "S1H54A"),
        (0x0310, ""),
        (0x0320, sn),
        (0x0330, ""),
        (0x0340, ""),
        (0x0350, ""),
        (0x0360, "SPS-MSA 12G LFF "),
        (0x0370, "Chassis"),
    ]
    vpd18 = _build_step07_customer_vpd_block(
        18,
        "Midplane Customer A - (bus=1 addr=ach off=4096 size=4096)",
        sn,
        "P62783-001",
        mid_high,
    )
    vpd19 = _build_step07_customer_vpd_block(
        19,
        "Midplane Customer B - (bus=2 addr=ach off=4096 size=4096)",
        sn,
        "P62783-001",
        mid_high,
    )
    vpd49_1 = _build_step07_customer_vpd_block(
        49,
        "Canister Customer - (bus=3 addr=a0h off=1024 size=7168)",
        f"{sn[:-1]}N",
        "P12951-001",
        [(0x0360, "SPS-MSA 12G IO M"), (0x0370, "odule")],
    )
    vpd49_2 = _build_step07_customer_vpd_block(
        49,
        "Canister Customer - (bus=3 addr=a0h off=1024 size=7168)",
        f"{sn[:-1]}F",
        "P12951-001",
        [(0x0360, "SPS-MSA 12G IO M"), (0x0370, "odule")],
    )
    vpd60 = _build_step07_customer_vpd_block(
        60,
        "PSMI PCM 1 Customer - (bus=1 addr=7ch off=6144 size=2048)",
        f"{sn[:-1]}J",
        "P49169-001",
        [(0x0360, "SPS-MSA PWR supp"), (0x0370, "ly OneStor 580W "), (0x0380, "Plat AC")],
    )
    vpd61 = [
        f"{_TS_GEM}0180|Sending GEM cmd vpd 61 to device /dev/sg1, timeout limit: 60 seconds",
        f"{_TS_GEM}0068|Command executed in wbcli is: sudo /usr/local/bin/wbcli /dev/sg1 'vpd 61'",
    ] + _build_step07_customer_vpd_block(
        61,
        "PSMI PCM 2 Customer - (bus=1 addr=7eh off=6144 size=2048)",
        f"{sn[:-1]}K",
        "P49169-001",
        [(0x0360, "SPS-MSA PWR supp"), (0x0370, "ly OneStor 580W "), (0x0380, "Plat AC")],
    )
    val_sn = bad_val_sn or sn
    val18 = [
        f"{_TS}3898|Checking chassis customer VPD (ID = 18) ...",
        f"{_TS}3908|name: customer_sn, size: 32, want: RENDER, type: Ascii",
        f"{_TS}4001|                      got:  [{val_sn}]",
        f"{_TS}4004|result: match",
        f"{_TS}3908|name: tla_sn, size: 32, want: RENDER, type: Ascii",
        f"{_TS}4001|                      got:  [{val_sn}]",
        f"{_TS}4004|result: match",
    ]
    val19 = [
        f"{_TS}3898|Checking chassis customer VPD (ID = 19) ...",
        f"{_TS}3908|name: customer_sn, size: 32, want: RENDER, type: Ascii",
        f"{_TS}4001|                      got:  [{val_sn}]",
        f"{_TS}4004|result: match",
        f"{_TS}3908|name: tla_sn, size: 32, want: RENDER, type: Ascii",
        f"{_TS}4001|                      got:  [{val_sn}]",
        f"{_TS}4004|result: match",
    ]

    s07_lines = (
        [
            f"{_TS}0143|PARAMS (key=pn, path=*, default=) => '{pn}'",
            f"2026-12-04 09:38:01|INFO    |MainThread  |ctp.pcd.pcd_unitconfig|pcd_unitconfig.py|0081|Initializing PCD Object - {pn} (tla)",
        ]
        + vpd18
        + val18
        + vpd19
        + val19
        + (vpd61 if flip_pcm_order else vpd60)
        + (vpd60 if flip_pcm_order else vpd61)
        + vpd49_1
        + vpd49_2
        + fw_summary
    )
    _write_text(s07_log, "\n".join(s07_lines) + "\n")
    return unit_dir, s06_log, s07_log


class S1H54ReportsTest(unittest.TestCase):
    def test_detection_and_sn_extraction_without_psu_collision(self):
        self.assertTrue(s1h54.check_is_s1h54("jbod_cto_test_uut0_S1H54-62001_1VAD59B008_20261204-092528", ""))
        self.assertTrue(s1h54.check_is_s1h54("renamed_run", "S1H54A"))
        self.assertTrue(s1h54.check_is_s1h55("jbod_cto_test_uut0_S1H55-62001_1VAD59B00M_20261204-101318", ""))
        self.assertTrue(s1h54.check_is_s1h55("renamed_run", "S1H55A"))
        self.assertFalse(s1h54.check_is_s1h54("jbod_cto_test_uut0_S1H55-62001_1VAD59B00M_20261204-101318", ""))
        self.assertFalse(s1h54.check_is_s1h55("jbod_cto_test_uut0_S1H54-62001_1VAD59B008_20261204-092528", ""))
        self.assertEqual(
            app.detect_sns_from_folder("jbod_cto_test_uut0_S1H54-62001_1VAD59B008_20261204-092528"),
            ["1VAD59B008"],
        )
        self.assertEqual(
            app.detect_sns_from_folder("jbod_cto_test_uut0_S1H54-62001_ACVD38W024_20250929-100000"),
            ["ACVD38W024"],
        )
        self.assertEqual(
            app.detect_sns_from_folder("jbod_cto_test_uut0_S1H55-62001_1VAD59B00M_20261204-101318"),
            ["1VAD59B00M"],
        )
        for other in ("S1H41-62001", "S1H47-62001", "P61070-001", "0R4C4", "DYJW5", "G1JNY", "TYNP0", "11JVX"):
            self.assertFalse(s1h54.detect_s1h54_family_pn(f"uut0_{other}_SN12345678", other))

        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(tmp, folder_name="renamed_s1h54_run")
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(s1h54.check_is_s1h54("renamed_s1h54_run", "", test_results_dir=tr_dir))
            self.assertFalse(s1h54.check_is_s1h54("renamed_s1h54_run", "0R4C4", test_results_dir=tr_dir))

    def test_12_block_order_left_col_strip_and_format(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(tmp, flip_pcm_order=True)
            tr_dir = app.find_test_results_dir(str(unit_dir))
            lines, _ = s1h54.extract_s1h54_logs(tr_dir, "1VAD59B008")
            self.assertEqual(len(lines), 181)

            joined = "".join(lines)
            blocks = [blk.splitlines() for blk in joined.rstrip("\n").split("\n\n")]
            self.assertEqual(len(blocks), 12)
            self.assertEqual([len(b) for b in blocks], [23, 13, 21, 21, 15, 15, 16, 16, 8, 8, 7, 7])
            self.assertTrue(blocks[0][0].startswith("Canister firmware"))
            self.assertTrue(blocks[1][0].startswith("VPD 16 (1) - Midplane A"))
            self.assertIn("+", blocks[1][3])
            self.assertTrue(blocks[2][0].startswith("|0608|VPD 18 (1)"))
            self.assertTrue(blocks[3][0].startswith("|0608|VPD 19 (1)"))
            self.assertTrue(blocks[4][0].startswith("|0608|VPD 49 (1)"))
            self.assertTrue(blocks[5][0].startswith("|0608|VPD 49 (1)"))
            self.assertTrue(blocks[6][0].startswith("|0608|VPD 60 (1)"))
            self.assertTrue(blocks[7][0].startswith("|0608|VPD 61 (1)"))
            self.assertEqual(blocks[8][0], "VPD 40 (1) - PSMI PCM 1 A - (bus=1 addr=7ch off=0 size=6144)")
            self.assertEqual(blocks[9][0], "VPD 41 (1) - PSMI PCM 2 A - (bus=1 addr=7eh off=0 size=6144)")
            self.assertEqual(blocks[10][0], "VPD 48 (1) - Canister - (bus=3 addr=a0h off=0 size=1024)")
            self.assertEqual(blocks[11][0], "VPD 48 (1) - Canister - (bus=3 addr=a0h off=0 size=1024)")
            for line in blocks[8] + blocks[9] + blocks[10] + blocks[11]:
                self.assertNotIn("BEFORE", line)
                self.assertNotIn(" | ", line)
            self.assertNotIn("Sending GEM cmd vpd 61", joined)

    def test_end_to_end_folder_zip_and_golden_compare(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(tmp)
            zip_path = Path(tmp) / f"{unit_dir.name}.zip"
            _zip_directory(unit_dir, zip_path)

            out_dir = Path(tmp) / "out_dir"
            out_zip = Path(tmp) / "out_zip"
            res_dir = app.process_single_extraction(str(unit_dir), "1VAD59B008", str(out_dir), quiet=True)
            res_zip = app.process_single_extraction(str(zip_path), "1VAD59B008", str(out_zip), quiet=True)

            self.assertEqual(res_dir["unit_type"], "Chas S1H54")
            self.assertEqual(res_dir["controller"], "-")
            self.assertEqual(res_dir["warnings"], [])
            self.assertTrue(res_dir["out_dir"].endswith("S1H54-62001_1VAD59B008"))
            self.assertEqual(res_zip["out_dir"].endswith("S1H54-62001_1VAD59B008"), True)

            rep_dir = Path(res_dir["out_dir"]) / "1VAD59B008.txt"
            rep_zip = Path(res_zip["out_dir"]) / "1VAD59B008.txt"
            b_dir = rep_dir.read_bytes()
            b_zip = rep_zip.read_bytes()
            self.assertEqual(b_dir, b_zip)
            self.assertIn(b"\r\n", b_dir)
            self.assertFalse(b_dir.endswith(b"\r\n"))
            for ln in b_dir.decode("utf-8").splitlines():
                self.assertEqual(ln, ln.rstrip())

            sample_dir = Path(tmp) / "sample"
            shutil.copytree(res_dir["out_dir"], sample_dir)
            ok, diffs = app.compare_with_golden_sample(res_zip["out_dir"], str(sample_dir))
            self.assertTrue(ok, msg=diffs)

            (sample_dir / "1VAD59B008.txt").write_text("tampered\n", encoding="utf-8")
            ok_after, _ = app.compare_with_golden_sample(res_zip["out_dir"], str(sample_dir))
            self.assertFalse(ok_after)

    def test_batch_scan_and_cycle_time_summary(self):
        with _long_temp_dir() as tmp:
            logs_root = Path(tmp) / "logs"
            out_dir = Path(tmp) / "batch_out"
            _write_synthetic_s1h54_unit(logs_root)
            items = app.scan_parent_folder_for_logs(str(logs_root), default_output_base=str(out_dir))
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0][1], "1VAD59B008")

            results = app.run_batch_extraction(items, max_workers=1, export_csv=True)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["unit_type"], "Chas S1H54")
            self.assertEqual(results[0]["status"], "SUCCESS")

            csv_path = out_dir / "Cycle_Time_Summary.csv"
            self.assertTrue(csv_path.is_file())
            with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]["Product_Family"], "Chas S1H54")
            self.assertEqual(rows[0]["Part_Number"], "S1H54-62001")

            ct_csv = Path(tmp) / "ct.csv"
            ct_res = app.run_cycle_time_analysis(items, output_csv_path=str(ct_csv))
            self.assertEqual(ct_res[0]["unit_type"], "Chas S1H54")

    def test_fail_before_write_on_wrong_sn_or_missing_blocks(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(tmp)
            out_bad = Path(tmp) / "bad_sn"
            with self.assertRaisesRegex(ValueError, "does not match target SN"):
                app.process_single_extraction(str(unit_dir), "WRONG_SN99", str(out_bad), quiet=True)
            self.assertFalse((out_bad / "S1H54-62001_WRONG_SN99").exists())

        with _long_temp_dir() as tmp2:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(tmp2, bad_val_sn="OTHER_SN01")
            out_bad2 = Path(tmp2) / "bad_val"
            with self.assertRaisesRegex(ValueError, "validation"):
                app.process_single_extraction(str(unit_dir), "1VAD59B008", str(out_bad2), quiet=True)
            self.assertFalse((out_bad2 / "S1H54-62001_1VAD59B008").exists())

        with _long_temp_dir() as tmp3:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(tmp3, missing_vpd48_count=True)
            out_bad3 = Path(tmp3) / "missing_vpd48"
            with self.assertRaisesRegex(ValueError, "VPD 48"):
                app.process_single_extraction(str(unit_dir), "1VAD59B008", str(out_bad3), quiet=True)
            self.assertFalse((out_bad3 / "S1H54-62001_1VAD59B008").exists())

    def test_s1h55_end_to_end_pcd_fallback_batch_and_fail_before_write(self):
        with _long_temp_dir() as tmp:
            unit_dir, _, _ = _write_synthetic_s1h54_unit(
                tmp,
                pn="S1H55-62001",
                sn="1VAD59B00M",
                folder_name="renamed_s1h55_run",
            )
            tr_dir = app.find_test_results_dir(str(unit_dir))
            self.assertTrue(s1h54.check_is_s1h55("renamed_s1h55_run", "", test_results_dir=tr_dir))
            self.assertFalse(s1h54.check_is_s1h54("renamed_s1h55_run", "", test_results_dir=tr_dir))

            zip_path = Path(tmp) / "jbod_cto_test_uut0_S1H55-62001_1VAD59B00M_20261204-101318.zip"
            _zip_directory(unit_dir, zip_path)

            out_dir = Path(tmp) / "out_dir"
            out_zip = Path(tmp) / "out_zip"
            res_dir = app.process_single_extraction(str(unit_dir), "1VAD59B00M", str(out_dir), quiet=True)
            res_zip = app.process_single_extraction(str(zip_path), "1VAD59B00M", str(out_zip), quiet=True)

            self.assertEqual(res_dir["unit_type"], "Chas S1H55")
            self.assertEqual(res_dir["controller"], "-")
            self.assertEqual(res_dir["warnings"], [])
            self.assertTrue(res_dir["out_dir"].endswith("S1H55-62001_1VAD59B00M"))

            b_dir = (Path(res_dir["out_dir"]) / "1VAD59B00M.txt").read_bytes()
            b_zip = (Path(res_zip["out_dir"]) / "1VAD59B00M.txt").read_bytes()
            self.assertEqual(b_dir, b_zip)
            self.assertEqual(len(b_dir.decode("utf-8").splitlines()), 181)
            self.assertIn(b"\r\n", b_dir)
            self.assertFalse(b_dir.endswith(b"\r\n"))

            bad_out = Path(tmp) / "bad_s1h55"
            with self.assertRaisesRegex(ValueError, r"S1H55-62001:.*does not match target SN"):
                app.process_single_extraction(str(unit_dir), "WRONG_SN55", str(bad_out), quiet=True)
            self.assertFalse((bad_out / "S1H55-62001_WRONG_SN55").exists())

        with _long_temp_dir() as tmp_batch:
            logs_root = Path(tmp_batch) / "logs"
            out_batch = Path(tmp_batch) / "batch_out"
            _write_synthetic_s1h54_unit(logs_root, pn="S1H55-62001", sn="1VAD59B00M")
            items = app.scan_parent_folder_for_logs(str(logs_root), default_output_base=str(out_batch))
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0][1], "1VAD59B00M")

            results = app.run_batch_extraction(items, max_workers=1, export_csv=True)
            self.assertEqual(results[0]["unit_type"], "Chas S1H55")
            with open(out_batch / "Cycle_Time_Summary.csv", "r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]["Product_Family"], "Chas S1H55")
            self.assertEqual(rows[0]["Part_Number"], "S1H55-62001")


if __name__ == "__main__":
    unittest.main()
