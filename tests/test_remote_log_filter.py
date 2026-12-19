# -*- coding: utf-8 -*-
"""Unit tests for Package A: smart stage/status log filtering, remote .zip PASS/FAIL detection, config & CLI flags."""
import base64
import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

import extract_mfg_logs as app
from module import config as m_config
from module.local_config import DEFAULT_SETTINGS, load_local_config
from module.log_finder import (
    RemoteLogEntry,
    apply_smart_log_filter,
    detect_log_stage,
    filter_entries,
    inspect_zip_test_result,
    normalize_stage_filter,
    normalize_status_filter,
)
from module.remote_fetcher import SshLogService


def _decode_ps_encoded_command(cmd: str) -> str:
    marker = "-EncodedCommand "
    idx = cmd.index(marker) + len(marker)
    b64 = cmd[idx:].strip()
    return base64.b64decode(b64).decode("utf-16le")


def _make_zip_log(zip_path: Path, stem: str, metadata: str = "", log_tail: str = "") -> None:
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if metadata:
            zf.writestr(f"{stem}/ctp_log_metadata.yaml", metadata)
        if log_tail:
            zf.writestr(f"{stem}/{stem}.log", log_tail)


class RemoteLogFilterTest(unittest.TestCase):
    def setUp(self):
        hist_dir = tempfile.TemporaryDirectory()
        self.addCleanup(hist_dir.cleanup)
        hist_patch = patch.object(m_config, "HISTORY_FILE", Path(hist_dir.name) / "recent_history.json")
        hist_patch.start()
        self.addCleanup(hist_patch.stop)

    def test_detect_log_stage_and_normalizers(self):
        cases = [
            ("rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261014-124955", "rbod_fin2"),
            ("jbod_cto_test_uut0_TYNP0_SGFVN2646836282_20261111-145548.zip", "jbod_cto"),
            ("rbod_fin1_test_uut0_S1H44-62001_1VAD4ZB02F_20261014-100000", "rbod_fin1"),
            ("rbod_bft_test_uut0_BAFVN262583617D_20260716-100011", "rbod_bft"),
            ("rbod_fqa_test_uut0_S1H41-62001_1VAD4ZB004_20261106-170516", "rbod_fqa"),
            ("psu_test_uut2_DYJW5_PMV1104029G006Q_20261001-130549.tar.gz", "psu"),
            ("chassis_generic_test_uut0_TYNP0_SGFVN26468361A2_20261110-220121", "chassis_generic"),
            ("custom_unknown_pkg_20261110-010203", "other"),
        ]
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(detect_log_stage(name), expected)
                entry = RemoteLogEntry(name, f"/logs/{name}", 100.0, "dir", "PASS")
                self.assertEqual(entry.stage, expected)

        self.assertEqual(normalize_stage_filter("fin2, cto; fin2"), ("rbod_fin2", "jbod_cto"))
        self.assertEqual(normalize_stage_filter("generic,psu_test"), ("chassis_generic", "psu"))
        self.assertIsNone(normalize_stage_filter("all"))
        self.assertIsNone(normalize_stage_filter(["rbod_fin2", "*"]))
        self.assertIsNone(normalize_stage_filter(None))

        self.assertEqual(normalize_status_filter("p"), "PASS")
        self.assertEqual(normalize_status_filter("PASS"), "PASS")
        self.assertEqual(normalize_status_filter("fail"), "FAIL")
        self.assertEqual(normalize_status_filter("running"), "RUN")
        self.assertIsNone(normalize_status_filter("all"))
        self.assertIsNone(normalize_status_filter(None))
        with self.assertRaises(ValueError):
            normalize_status_filter("invalid_status")

    def test_smart_filter_priority_and_two_tier_fallback(self):
        e_fin2_pass = RemoteLogEntry("rbod_fin2_test_uut0_SN1_20261106-100000", "/logs/1", 100.0, "dir", "PASS")
        e_fin1_pass = RemoteLogEntry("rbod_fin1_test_uut0_SN1_20261106-110000", "/logs/2", 200.0, "dir", "PASS")
        e_fin2_fail = RemoteLogEntry("rbod_fin2_test_uut0_SN1_20261106-120000", "/logs/3", 300.0, "dir", "FAIL")

        # Strict match prefers older rbod_fin2 PASS over newer fin1 PASS and fin2 FAIL
        res = apply_smart_log_filter(
            [e_fin2_pass, e_fin1_pass, e_fin2_fail],
            stages=("rbod_fin2", "jbod_cto"),
            status_filter="PASS",
            fallback_if_no_match=True,
            allow_status_fallback=False,
        )
        self.assertEqual(res.entries, [e_fin2_pass])
        self.assertFalse(res.used_fallback)
        self.assertEqual(len(res.all_time_entries), 3)

        # Tier 1 fallback: keep PASS on non-primary stage (e.g. psu_test)
        e_psu_pass = RemoteLogEntry("psu_test_uut2_DYJW5_PM1_20261106-090000", "/logs/p1", 150.0, "dir", "PASS")
        e_psu_fail = RemoteLogEntry("psu_test_uut2_DYJW5_PM1_20261106-100000", "/logs/p2", 250.0, "dir", "FAIL")
        res_t1 = apply_smart_log_filter(
            [e_psu_pass, e_psu_fail],
            stages=("rbod_fin2", "jbod_cto"),
            status_filter="PASS",
            fallback_if_no_match=True,
            allow_status_fallback=False,
        )
        self.assertEqual(res_t1.entries, [e_psu_pass])
        self.assertTrue(res_t1.used_fallback)
        self.assertIn("fallback", res_t1.fallback_reason.lower())

        # Tier 2 fallback blocked when allow_status_fallback=False (non-interactive auto/batch)
        res_t2_blocked = apply_smart_log_filter(
            [e_fin2_fail],
            stages=("rbod_fin2", "jbod_cto"),
            status_filter="PASS",
            fallback_if_no_match=True,
            allow_status_fallback=False,
        )
        self.assertEqual(res_t2_blocked.entries, [])
        self.assertFalse(res_t2_blocked.used_fallback)
        self.assertEqual(res_t2_blocked.all_time_entries, [e_fin2_fail])

        # Tier 2 fallback allowed when interactive/list-only
        res_t2_open = apply_smart_log_filter(
            [e_fin2_fail],
            stages=("rbod_fin2", "jbod_cto"),
            status_filter="PASS",
            fallback_if_no_match=True,
            allow_status_fallback=True,
        )
        self.assertEqual(res_t2_open.entries, [e_fin2_fail])
        self.assertTrue(res_t2_open.used_fallback)

        # Explicit filter with fallback disabled returns empty cleanly
        res_strict = apply_smart_log_filter(
            [e_psu_pass],
            stages=("rbod_fin2",),
            status_filter="PASS",
            fallback_if_no_match=False,
            allow_status_fallback=True,
        )
        self.assertEqual(res_strict.entries, [])
        self.assertFalse(res_strict.used_fallback)

        # Backward-compatible filter_entries still works with new optional kwargs
        self.assertEqual(filter_entries([e_fin2_pass, e_fin1_pass, e_fin2_fail], stages=["rbod_fin2"], status_filter="PASS"), [e_fin2_pass])

    def test_inspect_zip_test_result_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_pass = root / "rbod_fin2_test_SN1_20261106-100000.zip"
            p_fail = root / "rbod_fin2_test_SN1_20261106-110000.zip"
            p_run_pass = root / "jbod_cto_test_SN1_20261106-120000.zip"
            p_log_fail = root / "jbod_cto_test_SN1_20261106-130000.zip"
            p_bad = root / "corrupt_SN1.zip"

            _make_zip_log(p_pass, p_pass.stem, metadata="TEST_STATUS: COMPLETED\n")
            _make_zip_log(p_fail, p_fail.stem, metadata="TEST_STATUS: COMPLETED\nFAIL_CODE: E123\n")
            _make_zip_log(p_run_pass, p_run_pass.stem, metadata="TEST_STATUS: RUNNING\n", log_tail="Script test_all passed\n")
            _make_zip_log(p_log_fail, p_log_fail.stem, log_tail="Failure routine duration: 12s\n")
            p_bad.write_bytes(b"not a valid zip file")

            self.assertEqual(inspect_zip_test_result(p_pass), "PASS")
            self.assertEqual(inspect_zip_test_result(p_fail), "FAIL")
            self.assertEqual(inspect_zip_test_result(p_run_pass), "PASS")
            self.assertEqual(inspect_zip_test_result(p_log_fail), "FAIL")
            self.assertEqual(inspect_zip_test_result(p_bad), "-")

    def test_linux_find_command_includes_zip_inspection(self):
        cmd = SshLogService._build_linux_find_command("/CTP/logs/test", "SN123")
        self.assertIn("*.zip|*.ZIP", cmd)
        self.assertIn("ctp_log_metadata.yaml", cmd)
        self.assertIn("$stem/$stem.log", cmd)

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell execution test")
    def test_windows_find_command_executes_against_real_zips(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            z_pass = root / "rbod_fin2_test_uut0_SN999_20261106-100000.zip"
            z_fail = root / "jbod_cto_test_uut0_SN999_20261106-110000.zip"
            z_run_pass = root / "jbod_cto_test_uut0_SN999_20261106-120000.zip"
            d_pass = root / "rbod_fin2_test_uut0_SN999_20261106-130000"

            _make_zip_log(z_pass, z_pass.stem, metadata="TEST_STATUS: COMPLETED\n")
            _make_zip_log(z_fail, z_fail.stem, metadata="TEST_STATUS: ERROR\n")
            _make_zip_log(z_run_pass, z_run_pass.stem, metadata="TEST_STATUS: RUNNING\n", log_tail="updated test PASS successfully\n")
            d_pass.mkdir()
            (d_pass / "ctp_log_metadata.yaml").write_text("TEST_STATUS: COMPLETED\n", encoding="utf-8")

            cmd = SshLogService._build_windows_find_command(str(root), "SN999")
            decoded = _decode_ps_encoded_command(cmd)
            self.assertIn("ZipFile", decoded)

            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", decoded],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            entries = SshLogService._parse_find_output(proc.stdout, str(root))
            by_name = {e.name: e for e in entries}
            self.assertEqual(len(by_name), 4, msg=proc.stdout)
            self.assertEqual(by_name[z_pass.name].test_result, "PASS")
            self.assertEqual(by_name[z_fail.name].test_result, "FAIL")
            self.assertEqual(by_name[z_run_pass.name].test_result, "PASS")
            self.assertEqual(by_name[d_pass.name].test_result, "PASS")

    def test_remote_auto_selects_fin2_pass_and_rejects_only_fail_noninteractive(self):
        e_fin2_pass = RemoteLogEntry("rbod_fin2_test_uut0_SGFTEST_20261106-100000", "/logs/1", 100.0, "dir", "PASS")
        e_fin1_pass = RemoteLogEntry("rbod_fin1_test_uut0_SGFTEST_20261106-110000", "/logs/2", 200.0, "dir", "PASS")
        e_fin2_fail = RemoteLogEntry("rbod_fin2_test_uut0_SGFTEST_20261106-120000", "/logs/3", 300.0, "dir", "FAIL")

        svc = MagicMock(is_connected=True, remote_os="linux", username="root")
        svc.find_matching_entries.return_value = ([e_fin2_fail, e_fin1_pass, e_fin2_pass], "/CTP/logs/test")
        svc.fetch_selective_log_to_temp.return_value = (Path("/tmp/fake"), None)

        fake_extract_res = {
            "sn": "SGFTEST",
            "unit_type": "Chas",
            "controller": "-",
            "status": "SUCCESS",
            "error": "",
            "out_dir": "/out/SGFTEST",
            "cycle_time": "10m",
            "metadata": {},
            "warnings": [],
        }
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), patch(
            "module.extraction_workflows.process_single_extraction", return_value=dict(fake_extract_res)
        ):
            results = app.process_remote_extraction(
                ".174", "SGFTEST", output_base_raw=tmp, interactive=False, export_csv=False, ssh_service=svc
            )
        self.assertEqual(results[0]["status"], "SUCCESS")
        self.assertEqual(svc.fetch_selective_log_to_temp.call_args[0][0], e_fin2_pass)

        # Non-interactive with only FAIL -> refuses to download and exports retry_failed.csv
        svc_fail = MagicMock(is_connected=True, remote_os="linux", username="root")
        svc_fail.find_matching_entries.return_value = ([e_fin2_fail], "/CTP/logs/test")
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            results = app.process_remote_extraction(
                ".174", "SGFTEST", output_base_raw=tmp, interactive=False, export_csv=True, ssh_service=svc_fail
            )
            self.assertEqual(results[0]["status"], "FAIL")
            svc_fail.fetch_selective_log_to_temp.assert_not_called()
            retry_csv = Path(tmp) / "retry_failed.csv"
            self.assertTrue(retry_csv.is_file())
            with open(retry_csv, "r", encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 2)

        # all_logs=True, diagnose=True, and status_filter='fail' allow fetching FAIL
        for kwargs in (
            {"all_logs": True},
            {"diagnose": True},
            {"status_filter": "fail"},
        ):
            with self.subTest(kwargs=kwargs), tempfile.TemporaryDirectory() as tmp, redirect_stdout(
                io.StringIO()
            ), patch("module.extraction_workflows.process_single_extraction", return_value=dict(fake_extract_res)):
                svc_ok = MagicMock(is_connected=True, remote_os="linux", username="root")
                svc_ok.find_matching_entries.return_value = ([e_fin2_fail], "/CTP/logs/test")
                svc_ok.fetch_selective_log_to_temp.return_value = (Path("/tmp/fake"), None)
                results = app.process_remote_extraction(
                    ".174", "SGFTEST", output_base_raw=tmp, interactive=False, export_csv=False, ssh_service=svc_ok, **kwargs
                )
                self.assertEqual(results[0]["status"], "SUCCESS")
                svc_ok.fetch_selective_log_to_temp.assert_called_once()

    def test_remote_download_only_and_interactive_show_all(self):
        e_fin2_pass = RemoteLogEntry("rbod_fin2_test_uut0_SGFTEST_20261106-100000.zip", "/logs/pass.zip", 100.0, "file", "PASS")
        e_fin2_fail = RemoteLogEntry("rbod_fin2_test_uut0_SGFTEST_20261106-120000.zip", "/logs/fail.zip", 300.0, "file", "FAIL")

        # download_only with explicit output_base_raw
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), patch(
            "module.extraction_workflows.process_single_extraction"
        ) as mock_extract:
            svc = MagicMock(is_connected=True, remote_os="linux", username="root")
            svc.find_matching_entries.return_value = ([e_fin2_fail, e_fin2_pass], "/CTP/logs/test")
            svc.download_entry.return_value = Path(tmp) / e_fin2_pass.name
            results = app.process_remote_extraction(
                ".174", "SGFTEST", output_base_raw=tmp, download_only=True, export_csv=False, ssh_service=svc
            )
            self.assertEqual(results[0]["status"], "SUCCESS")
            self.assertEqual(results[0]["unit_type"], "DOWNLOAD-ONLY")
            svc.download_entry.assert_called_once_with(e_fin2_pass, Path(tmp), selective=False)
            mock_extract.assert_not_called()

        # download_only default target -> downloads/<host>
        with tempfile.TemporaryDirectory() as tmp_dl, redirect_stdout(io.StringIO()), patch(
            "module.extraction_workflows.get_default_downloads_dir", return_value=tmp_dl
        ):
            svc = MagicMock(is_connected=True, remote_os="linux", username="root")
            svc.find_matching_entries.return_value = ([e_fin2_pass], "/CTP/logs/test")
            expected_dir = Path(tmp_dl) / "172.19.116.174"
            svc.download_entry.return_value = expected_dir / e_fin2_pass.name
            results = app.process_remote_extraction(
                ".174", "SGFTEST", download_only=True, export_csv=False, ssh_service=svc
            )
            self.assertEqual(results[0]["status"], "SUCCESS")
            svc.download_entry.assert_called_once_with(e_fin2_pass, expected_dir, selective=False)

        # Interactive 'S' expands hidden entries so user can pick FAIL entry #1
        inputs = iter(["S", "1"])
        svc_i = MagicMock(is_connected=True, remote_os="linux", username="root")
        svc_i.find_matching_entries.return_value = ([e_fin2_fail, e_fin2_pass], "/CTP/logs/test")
        svc_i.download_entry.return_value = Path("/tmp/fail.zip")
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), patch.object(
            app.sys.stdin, "isatty", return_value=True
        ), patch.object(app, "safe_input", side_effect=lambda *a, **k: next(inputs)):
            results = app.process_remote_extraction(
                ".174", "SGFTEST", output_base_raw=tmp, interactive=True, download_only=True, export_csv=False, ssh_service=svc_i
            )
        self.assertEqual(results[0]["status"], "SUCCESS")
        svc_i.download_entry.assert_called_once_with(e_fin2_fail, Path(tmp), selective=False)

    def test_batch_forwards_filter_flags(self):
        fake_svc = MagicMock(is_connected=True)
        captured = {}

        def fake_remote(**kwargs):
            captured.update(kwargs)
            return [{
                "sn": kwargs["raw_sn"],
                "source_target": kwargs["raw_ip"],
                "output_base": "downloads",
                "unit_type": "DOWNLOAD-ONLY",
                "controller": "RBOD_FIN2",
                "status": "SUCCESS",
                "error": "",
                "out_dir": "downloads/x.zip",
                "cycle_time": "N/A",
                "metadata": {},
                "warnings": [],
            }]

        with redirect_stdout(io.StringIO()), patch("module.remote_fetcher.SshLogService", return_value=fake_svc):
            from module.extraction_workflows import run_batch_extraction as _run_batch

            _run_batch(
                [("116.174", "SN001", "")],
                max_workers=1,
                export_csv=False,
                stages="rbod_fin2",
                status_filter="pass",
                all_logs=False,
                download_only=True,
                keep_raw_zip=True,
                extract_remote=fake_remote,
                show_summary=lambda _: None,
            )
        self.assertEqual(captured["stages"], "rbod_fin2")
        self.assertEqual(captured["status_filter"], "pass")
        self.assertFalse(captured["all_logs"])
        self.assertTrue(captured["download_only"])
        self.assertTrue(captured["keep_raw_zip"])
        self.assertIsNone(captured["output_base_raw"])

    def test_local_config_backward_compat_and_validation(self):
        self.assertEqual(DEFAULT_SETTINGS["log_filter"]["default_stages"], ["rbod_fin2", "jbod_cto"])
        self.assertEqual(DEFAULT_SETTINGS["log_filter"]["default_status"], "PASS")
        self.assertTrue(DEFAULT_SETTINGS["log_filter"]["auto_pick_latest"])
        self.assertTrue(DEFAULT_SETTINGS["log_filter"]["fallback_if_no_match"])

        with tempfile.TemporaryDirectory() as tmp:
            legacy_cfg = Path(tmp) / "config.json"
            legacy_data = {k: v for k, v in DEFAULT_SETTINGS.items() if k != "log_filter"}
            legacy_cfg.write_text(json.dumps(legacy_data), encoding="utf-8")
            loaded = load_local_config(legacy_cfg)
            self.assertEqual(loaded["log_filter"]["default_stages"], ["rbod_fin2", "jbod_cto"])
            self.assertEqual(loaded["log_filter"]["default_status"], "PASS")

            # Lowercase status normalized to uppercase
            valid_cfg = Path(tmp) / "valid.json"
            valid_data = json.loads(json.dumps(DEFAULT_SETTINGS))
            valid_data["log_filter"]["default_status"] = "pass"
            valid_cfg.write_text(json.dumps(valid_data), encoding="utf-8")
            self.assertEqual(load_local_config(valid_cfg)["log_filter"]["default_status"], "PASS")

            # Invalid status rejected
            bad_status_cfg = Path(tmp) / "bad_status.json"
            bad_data = json.loads(json.dumps(DEFAULT_SETTINGS))
            bad_data["log_filter"]["default_status"] = "UNKNOWN"
            bad_status_cfg.write_text(json.dumps(bad_data), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_local_config(bad_status_cfg)

            # Invalid stages list rejected
            bad_stages_cfg = Path(tmp) / "bad_stages.json"
            bad_s_data = json.loads(json.dumps(DEFAULT_SETTINGS))
            bad_s_data["log_filter"]["default_stages"] = [""]
            bad_stages_cfg.write_text(json.dumps(bad_s_data), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_local_config(bad_stages_cfg)

    def test_cli_help_lists_new_flags(self):
        proc = subprocess.run(
            [sys.executable, "-B", "extract_mfg_logs.py", "--help"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        for flag in ("--stage", "--status", "--all-logs", "--download-only"):
            self.assertIn(flag, proc.stdout)


if __name__ == "__main__":
    unittest.main()
