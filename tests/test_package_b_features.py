# -*- coding: utf-8 -*-
"""Unit tests for Package B: Stage column, local --batch-dir smart dedup, and profile-aware selective fetch."""
import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

import extract_mfg_logs as app
from module.log_finder import (
    RemoteLogEntry,
    _display_width,
    format_entries_table,
    format_entries_table_colored,
    format_stage_label,
    get_local_log_timestamp,
    inspect_local_log_test_result,
)
from module.remote_fetcher import (
    SshLogService,
    get_selective_step_keywords,
    should_keep_selective_relpath,
)

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE_RE.sub("", text)


def _create_fake_unit_dir(
    root: Path,
    name: str,
    metadata: str = "",
    results_json: dict = None,
    step_names=("01-dummy_step",),
) -> Path:
    unit = root / name
    tr = unit / "job-1" / "test-results"
    tr.mkdir(parents=True, exist_ok=True)
    for step in step_names:
        sdir = tr / step
        sdir.mkdir(exist_ok=True)
        (sdir / "debug.log").write_text("ok\n", encoding="utf-8")
    if metadata:
        (unit / "ctp_log_metadata.yaml").write_text(metadata, encoding="utf-8")
    if results_json is not None:
        (unit / "job-1" / "results.json").write_text(json.dumps(results_json), encoding="utf-8")
    return unit


class PackageBFeaturesTest(unittest.TestCase):
    def test_six_column_stage_table_alignment_and_narrow_wrap(self):
        self.assertEqual(format_stage_label("rbod_fin2"), "RBOD FIN2")
        self.assertEqual(format_stage_label("jbod_cto"), "JBOD CTO")
        self.assertEqual(format_stage_label("psu"), "PSU")
        self.assertEqual(format_stage_label("chassis_generic"), "GENERIC")
        self.assertEqual(format_stage_label("rbod_bft"), "RBOD BFT")
        self.assertEqual(format_stage_label("other"), "-")

        entries = [
            RemoteLogEntry("rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261014-124955", "/l/1", 1791982195.0, "dir", "PASS"),
            RemoteLogEntry("jbod_cto_test_uut0_TYNP0_SGFVN2646836282_20261111-145548.zip", "/l/2", 1794408948.0, "file", "FAIL"),
            RemoteLogEntry("psu_test_uut2_DYJW5_PMV1104029G006Q_20261001-130549", "/l/3", 1790861149.0, "dir", "RUN"),
            RemoteLogEntry("chassis_generic_test_uut0_TYNP0_SGFVN26468361A2_20261110-220121", "/l/4", 1794348081.0, "dir", "-"),
            RemoteLogEntry("unknown_pkg_20260901-010203", "/l/5", 1788224523.0, "file", "-"),
        ]
        rendered = format_entries_table_colored(entries)
        raw_lines = [_strip_ansi(ln) for ln in rendered.splitlines()]
        self.assertEqual(len(raw_lines), len(entries) + 4)
        self.assertEqual(len({_display_width(ln) for ln in raw_lines}), 1)
        self.assertEqual(len({len(ln) for ln in raw_lines}), 1)
        self.assertIn("Công đoạn", raw_lines[1])
        self.assertIn("RBOD FIN2", rendered)
        self.assertIn("JBOD CTO", rendered)
        self.assertIn("GENERIC", rendered)

        plain = format_entries_table(entries)
        self.assertIn("Công đoạn", plain)
        self.assertIn("RBOD FIN2", plain)

        for cols in (20, 40, 60, 80, 100, 120, 140):
            with self.subTest(cols=cols), patch("module.log_finder.sys.stdout.isatty", return_value=True), patch(
                "module.log_finder.shutil.get_terminal_size", return_value=os.terminal_size((cols, 30))
            ):
                out = _strip_ansi(format_entries_table_colored([entries[0]]))
                self.assertLess(max(_display_width(ln) for ln in out.splitlines()), cols)
                self.assertIn("RBOD FIN2", out.replace("\n", ""))
                self.assertIn(entries[0].end_time_str, out.replace("\n", ""))

    def test_local_inspection_and_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            u_pass = _create_fake_unit_dir(root, "rbod_fin2_test_SN1_20261101-100000", metadata="TEST_STATUS: COMPLETED\n")
            u_fail = _create_fake_unit_dir(root, "rbod_fin2_test_SN1_20261101-110000", results_json={"pass": 5, "failures": 1})
            u_rj_pass = _create_fake_unit_dir(root, "jbod_cto_test_SN2_20261102-090000", results_json={"pass": 10, "failures": 0})
            u_unk = _create_fake_unit_dir(root, "jbod_cto_test_SN3_20261103-080000")

            self.assertEqual(inspect_local_log_test_result(str(u_pass)), "PASS")
            self.assertEqual(inspect_local_log_test_result(str(u_fail)), "FAIL")
            self.assertEqual(inspect_local_log_test_result(str(u_rj_pass)), "PASS")
            self.assertEqual(inspect_local_log_test_result(str(u_unk)), "-")
            self.assertGreater(get_local_log_timestamp(str(u_fail)), get_local_log_timestamp(str(u_pass)))

    def test_scan_parent_folder_smart_dedup_and_multisns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Same SN: older fin2 PASS must beat newer fin1 PASS and newer fin2 FAIL
            u_fin2_pass = _create_fake_unit_dir(
                root, "rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261101-100000", metadata="TEST_STATUS: COMPLETED\n"
            )
            _create_fake_unit_dir(
                root, "rbod_fin1_test_uut0_S1H44-62001_1VAD4ZB02F_20261101-110000", metadata="TEST_STATUS: COMPLETED\n"
            )
            _create_fake_unit_dir(
                root, "rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261101-120000", metadata="TEST_STATUS: ERROR\n"
            )
            # Multi-SN package (2 canisters): both SNs must be kept
            u_multi = _create_fake_unit_dir(
                root,
                "jbod_cto_test_uut0_6GHWJ_SAFVN26468368F2_SAFVN26468368F9_20261111-031658",
                metadata="TEST_STATUS: COMPLETED\n",
            )
            # Only FAIL unit: skipped by default, returned with all_logs=True
            _create_fake_unit_dir(
                root, "rbod_fin2_test_uut0_S1H41-62001_1VAD4ZB999_20261102-120000", metadata="TEST_STATUS: FAIL\n"
            )
            # Synthetic unit with no metadata ('-'): preserved by safety net
            u_synth = _create_fake_unit_dir(
                root, "jbod_cto_test_uut0_TYNP0_SGFVN2646836282_20261111-145548"
            )

            with redirect_stdout(io.StringIO()):
                items = app.scan_parent_folder_for_logs(str(root), default_output_base=str(root / "out"))
            by_sn = {sn: path for path, sn, _ in items}
            self.assertEqual(by_sn.get("1VAD4ZB02F"), str(u_fin2_pass))
            self.assertEqual(by_sn.get("SAFVN26468368F2"), str(u_multi))
            self.assertEqual(by_sn.get("SAFVN26468368F9"), str(u_multi))
            self.assertEqual(by_sn.get("SGFVN2646836282"), str(u_synth))
            self.assertNotIn("1VAD4ZB999", by_sn)

            all_items = app.scan_parent_folder_for_logs(str(root), default_output_base=str(root / "out"), all_logs=True)
            self.assertEqual(len(all_items), 7)

    def test_selective_step_keywords_and_relpath_filter(self):
        fin2_kws = get_selective_step_keywords("rbod_fin2_test_uut0_S1H44-62001_SN1_20261014-124955")
        cto_kws = get_selective_step_keywords("jbod_cto_test_uut0_TYNP0_SN2_20261111-145548")
        self.assertIsNotNone(fin2_kws)
        self.assertIsNotNone(cto_kws)
        self.assertIsNone(get_selective_step_keywords("rbod_fin2_test_uut0_SN1", diagnose=True))
        self.assertIsNone(get_selective_step_keywords("psu_test_uut2_DYJW5_PM1"))

        self.assertTrue(should_keep_selective_relpath("pkg/ctp_log_metadata.yaml", fin2_kws))
        self.assertTrue(should_keep_selective_relpath("pkg/enc_logs/enc_a.log", fin2_kws))
        self.assertTrue(should_keep_selective_relpath("pkg/job-1/test-results/62-test_mfg_restore_default_setting/debug.log", fin2_kws))
        self.assertTrue(should_keep_selective_relpath("pkg/job-1/test-results/58-test_restore_defaults_factory_remove_certs/debug.log", fin2_kws))
        self.assertFalse(should_keep_selective_relpath("pkg/job-1/test-results/10-heavy_io_stress/debug.log", fin2_kws))
        self.assertFalse(should_keep_selective_relpath("pkg/serial_logs/console.log", fin2_kws))
        self.assertFalse(should_keep_selective_relpath("pkg/job-1/test-results/62-test_mfg_restore_default_setting/results.journal.sqlite", fin2_kws))

        self.assertTrue(should_keep_selective_relpath("pkg/test-results/06-write_vpd/debug.log", cto_kws))
        self.assertTrue(should_keep_selective_relpath("pkg/test-results/07-vpd_validation/debug.log", cto_kws))
        self.assertFalse(should_keep_selective_relpath("pkg/test-results/03-drive_burnin/debug.log", cto_kws))

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell selective precompress test")
    def test_windows_selective_precompress_prunes_non_fair_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = _create_fake_unit_dir(
                root,
                "rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261014-124955",
                metadata="TEST_STATUS: COMPLETED\n",
                results_json={"pass": 10},
                step_names=(
                    "10-heavy_io_stress",
                    "58-test_restore_defaults_factory_remove_certs",
                    "62-test_mfg_restore_default_setting",
                ),
            )
            serial_dir = pkg / "serial_logs"
            serial_dir.mkdir()
            (serial_dir / "huge.log").write_text("serial\n", encoding="utf-8")
            (pkg / "enc_logs").mkdir()
            (pkg / "enc_logs" / "enc.log").write_text("enc\n", encoding="utf-8")

            svc = SshLogService(host="127.0.0.1", username="u", password="p", show_progress=False)
            svc.remote_os = "windows"
            captured_cmds = []

            def fake_exec(cmd, timeout=None):
                captured_cmds.append(cmd)
                stdout = MagicMock()
                if len(captured_cmds) == 1:
                    b64 = cmd.split("-EncodedCommand ", 1)[1].strip()
                    ps_code = base64.b64decode(b64).decode("utf-16le")
                    proc = subprocess.run(
                        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_code],
                        capture_output=True,
                        text=True,
                        timeout=20,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                    stdout.channel.recv_exit_status.return_value = 0
                    stdout.read.return_value = proc.stdout.encode("utf-8")
                else:
                    stdout.channel.recv_exit_status.return_value = 0
                    stdout.read.return_value = b""
                stderr = MagicMock()
                stderr.read.return_value = b""
                return MagicMock(), stdout, stderr

            def fake_get(remote_file, local_file, callback=None):
                win_remote = remote_file.lstrip("/").replace("/", "\\")
                Path(local_file).write_bytes(Path(win_remote).read_bytes())

            fake_sftp = MagicMock()
            fake_sftp.get.side_effect = fake_get
            fake_ssh = MagicMock()
            fake_ssh.exec_command.side_effect = fake_exec
            fake_ssh.open_sftp.return_value = fake_sftp
            svc._ssh_client = fake_ssh

            entry = RemoteLogEntry(pkg.name, str(pkg), 1791982195.0, "dir", "PASS")
            out_dir = root / "dl"
            out_dir.mkdir(parents=True, exist_ok=True)
            zip_path = svc._try_remote_precompress_dir(
                entry,
                out_dir,
                selective=True,
                step_keywords=get_selective_step_keywords(entry.name),
            )
            self.assertIsNotNone(zip_path)
            self.assertTrue(zip_path.is_file())
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = [n.replace("\\", "/") for n in zf.namelist()]
            self.assertTrue(any("62-test_mfg_restore_default_setting/debug.log" in n for n in names), msg=names)
            self.assertTrue(any("58-test_restore_defaults_factory_remove_certs/debug.log" in n for n in names), msg=names)
            self.assertTrue(any("ctp_log_metadata.yaml" in n for n in names), msg=names)
            self.assertTrue(any("enc_logs/enc.log" in n for n in names), msg=names)
            self.assertFalse(any("10-heavy_io_stress" in n for n in names), msg=names)
            self.assertFalse(any("serial_logs" in n for n in names), msg=names)


if __name__ == "__main__":
    unittest.main()
