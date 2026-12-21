# -*- coding: utf-8 -*-
"""Unit tests for Package C: BridgeSessionPool, multi-station fleet scanner, unified table & CLI flags."""
import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

import extract_mfg_logs as app
from module import config as m_config
from module.bridge import BridgeSessionPool, BridgeSettings
from module.exceptions import SshConnectionError
from module.fleet_scanner import (
    FleetLogHit,
    format_fleet_hits_table_colored,
    is_transient_bridge_error,
    resolve_fleet_target_ips,
    scan_fleet_for_sns,
)
from module.log_finder import RemoteLogEntry, _display_width

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE_RE.sub("", text)


class FleetScannerTest(unittest.TestCase):
    def setUp(self):
        hist_dir = tempfile.TemporaryDirectory()
        self.addCleanup(hist_dir.cleanup)
        hist_patch = patch.object(m_config, "HISTORY_FILE", Path(hist_dir.name) / "recent_history.json")
        hist_patch.start()
        self.addCleanup(hist_patch.stop)

    def test_resolve_fleet_target_ips(self):
        all_active, desc = resolve_fleet_target_ips("all")
        self.assertEqual(len(all_active), 54)
        self.assertIn("54", desc)
        l13, _ = resolve_fleet_target_ips("line1-3")
        self.assertEqual(len(l13), 52)
        all_82, _ = resolve_fleet_target_ips("all-stations")
        self.assertEqual(len(all_82), 82)
        all_82_alias, _ = resolve_fleet_target_ips("all82")
        self.assertEqual(len(all_82_alias), 82)
        all_60, _ = resolve_fleet_target_ips("all60")
        self.assertEqual(len(all_60), 60)
        l14, _ = resolve_fleet_target_ips("line1-4")
        self.assertEqual(len(l14), 80)

        l3, _ = resolve_fleet_target_ips("line3")
        self.assertEqual(len(l3), 20)
        self.assertIn("172.19.116.174", l3)

        l1, _ = resolve_fleet_target_ips("l1")
        self.assertEqual(len(l1), 16)

        l4, _ = resolve_fleet_target_ips("line4")
        self.assertEqual(len(l4), 20)
        self.assertIn("172.19.116.120", l4)
        self.assertIn("172.19.116.101", l4)

        juno, _ = resolve_fleet_target_ips("juno")
        self.assertEqual(juno, ["172.19.116.161", "172.19.116.162"])

        bft, bft_desc = resolve_fleet_target_ips("bft")
        self.assertEqual(len(bft), 40)
        self.assertIn("40", bft_desc)
        self.assertIn("172.19.116.11", bft)
        self.assertIn("172.19.116.21", bft)
        self.assertIn("172.19.116.55", bft)
        self.assertNotIn("172.19.116.18", bft)
        self.assertNotIn("172.19.116.47", bft)
        self.assertNotIn("172.19.116.49", bft)
        bft_l6, _ = resolve_fleet_target_ips("line6")
        self.assertEqual(bft_l6, bft)
        bft_combo, _ = resolve_fleet_target_ips("l6, juno")
        self.assertEqual(len(bft_combo), 42)

        rng, _ = resolve_fleet_target_ips("172-175")
        self.assertEqual(
            rng,
            ["172.19.116.172", "172.19.116.173", "172.19.116.174", "172.19.116.175"],
        )
        rng2, _ = resolve_fleet_target_ips("116.180-182, 174")
        self.assertEqual(
            rng2,
            ["172.19.116.180", "172.19.116.181", "172.19.116.182", "172.19.116.174"],
        )
        with self.assertRaises(ValueError):
            resolve_fleet_target_ips("172.19.116.1-172.19.117.2")

    def test_bridge_session_pool_caps_channels_and_reuses_connectors(self):
        created = []
        closed = []

        def factory(settings):
            conn = MagicMock()
            conn.open_socket.side_effect = lambda h, p, t: (time.sleep(0.05), MagicMock())[1]
            conn.close.side_effect = lambda: closed.append(conn)
            created.append(conn)
            return conn

        settings = BridgeSettings(mode="bridge", host="172.21.168.241", username="u", password="p")
        pool = BridgeSessionPool(settings, max_channels_per_conn=2, max_conns=2, connector_factory=factory)

        errors = []

        def worker(idx):
            try:
                sock, release = pool.open_socket(f"172.19.116.{170 + idx}", 22, 5)
                time.sleep(0.05)
                release()
                release()  # idempotent release
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        pool.close()
        self.assertFalse(errors)
        self.assertLessEqual(len(created), 2)
        self.assertLessEqual(pool.peak_channels_per_conn, 2)
        self.assertEqual(len(closed), len(created))

    def test_scan_fleet_parallel_and_transient_recovery(self):
        self.assertTrue(is_transient_bridge_error("EOFError"))
        self.assertTrue(is_transient_bridge_error("WinError 10054 reset by peer"))
        self.assertFalse(is_transient_bridge_error("Sai tài khoản/mật khẩu SSH"))
        self.assertFalse(is_transient_bridge_error("Connection refused"))

        attempts = {}

        class FakeSvc:
            def __init__(self, host, **kwargs):
                self.host = host
                self.is_connected = False

            def connect(self):
                attempts[self.host] = attempts.get(self.host, 0) + 1
                if self.host == "172.19.116.174" and attempts[self.host] == 1:
                    raise SshConnectionError("EOFError while reading banner")
                if self.host == "172.19.116.175":
                    raise SshConnectionError("Connection refused")
                self.is_connected = True

            def find_matching_entries(self, remote_base, sn):
                if self.host == "172.19.116.174":
                    return (
                        [RemoteLogEntry(f"rbod_fin2_test_uut0_{sn}_20261106-100000", "/logs/1", 200.0, "dir", "PASS")],
                        "/CTP/logs/test",
                    )
                return [], "/CTP/logs/test"

            def disconnect(self):
                self.is_connected = False

        settings = BridgeSettings(mode="bridge", host="172.21.168.241", username="u", password="p")
        summary = scan_fleet_for_sns(
            ["172.19.116.172", "172.19.116.174", "172.19.116.175"],
            ["SN1"],
            bridge_settings=settings,
            max_workers=3,
            ssh_service_cls=FakeSvc,
            show_progress=False,
        )
        # .174 retried once after transient EOFError and succeeded
        self.assertEqual(attempts["172.19.116.174"], 2)
        # .175 NOT retried on permanent Connection refused
        self.assertEqual(attempts["172.19.116.175"], 1)
        self.assertEqual(summary.matched_hosts, ["172.19.116.174"])
        self.assertEqual(summary.empty_hosts, ["172.19.116.172"])
        self.assertIn("172.19.116.175", summary.unreachable_hosts)

    def test_fleet_table_alignment_and_narrow_wrap(self):
        hits = [
            FleetLogHit(
                ip="172.19.116.174",
                line_label="Line 3",
                host_badge="L3 .174",
                sn="1VAD4ZB02F",
                found_remote_path="/CTP/logs/test",
                entry=RemoteLogEntry("rbod_fin2_test_uut0_S1H44-62001_1VAD4ZB02F_20261014-124955", "/l/1", 1791982195.0, "dir", "PASS"),
            ),
            FleetLogHit(
                ip="172.19.116.143",
                line_label="Line 2",
                host_badge="L2 .143",
                sn="SGF1",
                found_remote_path="/CTP/logs/test",
                entry=RemoteLogEntry("jbod_cto_test_uut0_TYNP0_SGF1_20261111-145548.zip", "/l/2", 1794408948.0, "file", "FAIL"),
            ),
        ]
        rendered = format_fleet_hits_table_colored(hits)
        raw_lines = [_strip_ansi(ln) for ln in rendered.splitlines()]
        self.assertEqual(len(raw_lines), len(hits) + 4)
        self.assertEqual(len({_display_width(ln) for ln in raw_lines}), 1)
        self.assertEqual(len({len(ln) for ln in raw_lines}), 1)
        self.assertIn("Trạm", raw_lines[1])
        self.assertIn("L3 .174", rendered)
        self.assertIn("RBOD FIN2", rendered)

        for cols in (20, 40, 60, 80, 100, 120, 140):
            with self.subTest(cols=cols), patch("module.fleet_scanner.sys.stdout.isatty", return_value=True), patch(
                "module.fleet_scanner.shutil.get_terminal_size", return_value=os.terminal_size((cols, 30))
            ):
                out = _strip_ansi(format_fleet_hits_table_colored([hits[0]]))
                self.assertLess(max(_display_width(ln) for ln in out.splitlines()), cols)
                self.assertIn("L3 .174", out.replace("\n", ""))

    def test_process_fleet_picks_best_station_download_list_and_show_all(self):
        downloaded = []

        class FakeSvc:
            def __init__(self, host, **kwargs):
                self.host = host
                self.is_connected = False

            def connect(self):
                self.is_connected = True

            def find_matching_entries(self, remote_base, sn):
                if self.host == "172.19.116.172":
                    # Newer FAIL on station A
                    return (
                        [RemoteLogEntry(f"rbod_fin2_test_uut0_{sn}_20261106-120000.zip", "/l/fail.zip", 300.0, "file", "FAIL")],
                        "/CTP/logs/test",
                    )
                if self.host == "172.19.116.174":
                    # Older PASS on station B -> MUST win by default!
                    return (
                        [RemoteLogEntry(f"rbod_fin2_test_uut0_{sn}_20261106-100000.zip", "/l/pass.zip", 100.0, "file", "PASS")],
                        "/CTP/logs/test",
                    )
                return [], "/CTP/logs/test"

            def download_entry(self, entry, local_dir, selective=False):
                downloaded.append((self.host, entry.name, selective, str(local_dir)))
                return Path(local_dir) / entry.name

            def disconnect(self):
                self.is_connected = False

        # --download-only auto-picks Station B (.174) PASS over Station A (.172) newer FAIL
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            results = app.process_fleet_extraction(
                raw_scope="172,174",
                raw_sn="SGFTEST",
                output_base_raw=tmp,
                connection_mode="direct",
                download_only=True,
                export_csv=False,
                ssh_service_cls=FakeSvc,
            )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "SUCCESS")
        self.assertEqual(results[0]["unit_type"], "DOWNLOAD-ONLY")
        self.assertEqual(results[0]["source_target"], "172.19.116.174")
        self.assertEqual(downloaded[0][0], "172.19.116.174")
        self.assertFalse(downloaded[0][2])

        # --list-only does not download or create history
        downloaded.clear()
        with redirect_stdout(io.StringIO()):
            list_res = app.process_fleet_extraction(
                raw_scope="172,174",
                raw_sn="SGFTEST",
                connection_mode="direct",
                list_only=True,
                export_csv=False,
                ssh_service_cls=FakeSvc,
            )
        self.assertEqual(list_res[0]["unit_type"], "LIST-ONLY")
        self.assertEqual(downloaded, [])

        # Interactive 'S' expands across all stations and lets user pick Station A FAIL
        inputs = iter(["S", "1"])
        downloaded.clear()
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), patch.object(
            app.sys.stdin, "isatty", return_value=True
        ), patch.object(app, "safe_input", side_effect=lambda *a, **k: next(inputs)):
            i_res = app.process_fleet_extraction(
                raw_scope="172,174",
                raw_sn="SGFTEST",
                output_base_raw=tmp,
                connection_mode="direct",
                interactive=True,
                download_only=True,
                export_csv=False,
                ssh_service_cls=FakeSvc,
            )
        self.assertEqual(i_res[0]["source_target"], "172.19.116.172")
        self.assertIn("20261106-120000.zip", downloaded[0][1])

    def test_cli_help_lists_fleet_flags(self):
        proc = subprocess.run(
            [sys.executable, "-B", "extract_mfg_logs.py", "--help"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        for flag in ("--fleet-scan", "--scan-timeout"):
            self.assertIn(flag, proc.stdout)


if __name__ == "__main__":
    unittest.main()
