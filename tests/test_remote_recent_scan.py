# -*- coding: utf-8 -*-
"""Unit tests for Bridge-safe IP-only recent log scanning."""

import base64
import time
import unittest
from unittest.mock import MagicMock

from module.log_finder import RemoteLogEntry
from module.remote_commands import (
    DEFAULT_RECENT_SCAN_LIMIT,
    MAX_RECENT_SCAN_LIMIT,
    RECENT_SN_WILDCARD,
    build_linux_recent_command,
    build_windows_recent_command,
    clamp_recent_limit,
)
from module.remote_workflow import resolve_target_sns_for_entry, search_remote_recent_runs


class TestRemoteRecentScan(unittest.TestCase):
    def test_clamp_recent_limit(self):
        self.assertEqual(clamp_recent_limit(None), DEFAULT_RECENT_SCAN_LIMIT)
        self.assertEqual(clamp_recent_limit(""), DEFAULT_RECENT_SCAN_LIMIT)
        self.assertEqual(clamp_recent_limit("bad"), DEFAULT_RECENT_SCAN_LIMIT)
        self.assertEqual(clamp_recent_limit(0), 1)
        self.assertEqual(clamp_recent_limit(-5), 1)
        self.assertEqual(clamp_recent_limit("15"), 15)
        self.assertEqual(clamp_recent_limit(999), MAX_RECENT_SCAN_LIMIT)

    def test_linux_recent_command_sorts_and_heads_before_inspect(self):
        cmd = build_linux_recent_command("/CTP/logs/test", limit=7, stages=["rbod_fin2", "jbod_cto"])
        self.assertIn("-printf", cmd)
        self.assertIn("sort -nr | head -n 7", cmd)
        self.assertIn("rbod_fin2", cmd)
        self.assertIn("jbod_cto", cmd)
        self.assertIn("xargs -0 -r sh -c", cmd)
        # Ensure limit is clamped
        cmd_clamped = build_linux_recent_command("/CTP/logs/test", limit=999, stages=None)
        self.assertIn(f"head -n {MAX_RECENT_SCAN_LIMIT}", cmd_clamped)

    def test_windows_recent_command_sorts_and_selects_first_before_inspect(self):
        cmd = build_windows_recent_command("D:/CTP/logs", limit=5, stages=["rbod_fin2"])
        self.assertTrue(cmd.startswith("powershell -NoProfile -NonInteractive -EncodedCommand "))
        b64 = cmd.rsplit(" ", 1)[-1]
        script = base64.b64decode(b64).decode("utf-16le")
        self.assertIn("Sort-Object LastWriteTime -Descending", script)
        self.assertIn("Select-Object -First 5", script)
        self.assertIn("rbod_fin2", script)

    def test_search_remote_recent_runs_uses_buffer_and_returns_wildcard_sn(self):
        now = time.time()
        fake_svc = MagicMock()
        fake_svc.find_recent_entries.return_value = (
            [
                RemoteLogEntry(f"rbod_fin2_test_uut0_SN{i}_20261219-10000{i}", f"/CTP/logs/test/pkg{i}", now - i * 60, "dir", "PASS" if i % 2 == 0 else "FAIL")
                for i in range(6)
            ],
            "/CTP/logs/test",
        )
        res = search_remote_recent_runs(
            fake_svc,
            "/CTP/logs/test",
            recent_limit=2,
            stages=("rbod_fin2",),
            status_filter="PASS",
        )
        fake_svc.find_recent_entries.assert_called_once()
        self.assertEqual(fake_svc.find_recent_entries.call_args.kwargs["limit"], 4)
        self.assertEqual(len(res["items"]), 1)
        item = res["items"][0]
        self.assertEqual(item["sn"], RECENT_SN_WILDCARD)
        self.assertEqual(len(item["filter_result"].entries), 2)
        self.assertTrue(all(e.test_result == "PASS" for e in item["filter_result"].entries))

    def test_resolve_target_sns_for_wildcard_entry(self):
        detect_fn = lambda name: ["SGFVN26428364DE"] if "SGFVN26428364DE" in name else []
        self.assertEqual(
            resolve_target_sns_for_entry("jbod_cto_test_uut0_7PNTN_SGFVN26428364DE_20261024-074325", "*", detect_fn),
            ["SGFVN26428364DE"],
        )
        self.assertEqual(
            resolve_target_sns_for_entry("unknown_folder_name", "*", detect_fn),
            [],
        )


if __name__ == "__main__":
    unittest.main()
