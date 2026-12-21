# -*- coding: utf-8 -*-
"""Integration tests for zero-dependency stdlib Web Backend (module/web_*.py)."""

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch

from module.log_finder import RemoteLogEntry
from module.web_server import create_web_server


def _http_json(url, method="GET", body=None, headers=None):
    status, data, _ = _http_json_with_headers(url, method=method, body=body, headers=headers)
    return status, data


def _http_json_with_headers(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = dict(headers or {})
    if body is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8")), exc.headers


def _read_sse_events(url, timeout=10.0):
    events = []
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        cur_type = None
        for raw_line in resp:
            line = raw_line.decode("utf-8").strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("event:"):
                cur_type = line[6:].strip()
            elif line.startswith("data:"):
                payload = json.loads(line[5:].strip())
                events.append((cur_type or payload.get("type"), payload))
                if payload.get("type") == "done":
                    break
    return events


class _FakeSshService:
    def __init__(self, host, **_kwargs):
        self.host = host
        self.remote_os = "linux"
        self.username = "root"
        self.is_connected = False

    def connect(self):
        self.is_connected = True

    def disconnect(self):
        self.is_connected = False

    def find_matching_entries(self, _remote_path, sn):
        now = time.time()
        return [
            RemoteLogEntry(
                name=f"rbod_fin2_test_uut0_P61070-001_{sn}_20261201-080000",
                remote_path=f"/CTP/logs/test/rbod_fin2_test_uut0_P61070-001_{sn}_20261201-080000",
                mtime_epoch=now,
                entry_type="dir",
                test_result="PASS",
            ),
            RemoteLogEntry(
                name=f"rbod_bft_test_uut0_P61070-001_{sn}_20261201-060000",
                remote_path=f"/CTP/logs/test/rbod_bft_test_uut0_P61070-001_{sn}_20261201-060000",
                mtime_epoch=now - 3600,
                entry_type="dir",
                test_result="FAIL",
            ),
        ], "/CTP/logs/test"


class WebBackendApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.static_dir = self.tmp_dir / "dist"
        self.static_dir.mkdir()
        (self.static_dir / "index.html").write_text("<html><body>OK</body></html>", encoding="utf-8")
        self.reports_dir = self.tmp_dir / "reports"
        self.reports_dir.mkdir()

        self.srv = create_web_server(
            "127.0.0.1",
            0,
            static_dir=self.static_dir,
            lan_mode=False,
            app_version="1.8.8-test",
            mes_session_path=self.tmp_dir / ".mes_session.json",
        )
        self.port = self.srv.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self._tmp.cleanup()

    def test_health_stations_catalog_and_redacted_config(self):
        st, health = _http_json(f"{self.base_url}/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(health["ok"])
        self.assertEqual(health["version"], "1.8.8-test")
        self.assertFalse(health["authenticated"])
        self.assertEqual(health["role"], "viewer")

        st, stations = _http_json(f"{self.base_url}/api/system/stations")
        self.assertEqual(st, 200)
        self.assertEqual(len(stations["lines"]), 5)
        self.assertEqual(stations["total_stations"], 82)
        self.assertEqual(stations["active_stations"], 54)
        self.assertEqual(stations["bft_total_stations"], 40)
        self.assertEqual(stations["bft_active_stations"], 40)
        self.assertEqual(len(stations["bft_lines"]), 2)

        st, catalog = _http_json(f"{self.base_url}/api/system/catalog")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(catalog["count"], 20)

        fake_settings = {
            "network": {"ip_prefix": "172.19", "target_network": "172.19.0.0/16", "client_network": "172.21.0.0/16"},
            "bridge": {"host": "172.21.168.241", "username": "u", "password": "SECRET_BRIDGE_PW", "connection": "auto", "transport": "auto", "ssh_port": 22, "winrm_https": False},
            "ssh": {"username": "root", "password": "SECRET_SSH_PW", "port": 22, "fallback_credentials": [["fb", "SECRET_FB_PW"]]},
            "windows_ssh": {"username": "win", "password": "SECRET_WIN_PW"},
            "ui": {"auto_open_single": False, "auto_open_batch": False, "enable_clipboard_hint": True, "max_recent_history": 5},
            "log_filter": {"default_stages": ["rbod_fin2", "jbod_cto"], "default_status": "PASS", "auto_pick_latest": True, "fallback_if_no_match": True},
            "web_admin": {"username": "FT", "password": "123", "public_lan": True, "port": 8765},
        }
        with patch("module.web_handlers_system.m_config.LOCAL_SETTINGS", fake_settings), patch(
            "module.web_server.m_config.LOCAL_SETTINGS", fake_settings
        ):
            # Unauthenticated access to config must be blocked with 401
            st_unauth_get, _ = _http_json(f"{self.base_url}/api/system/config")
            st_unauth_put, _ = _http_json(f"{self.base_url}/api/system/config", method="PUT", body={"settings": {}})
            self.assertEqual(st_unauth_get, 401)
            self.assertEqual(st_unauth_put, 401)

            # Login as default Admin FT/123
            st_login, login_data, login_hdrs = _http_json_with_headers(
                f"{self.base_url}/api/auth/login",
                method="POST",
                body={"username": "FT", "password": "123"},
            )
            self.assertEqual(st_login, 200)
            self.assertTrue(login_data["authenticated"])
            self.assertEqual(login_data["role"], "admin")
            set_cookie = login_hdrs.get("Set-Cookie", "")
            cookie_hdr = set_cookie.split(";", 1)[0]
            self.assertTrue(cookie_hdr.startswith("ja_admin_session="))

            st_me, me_data = _http_json(f"{self.base_url}/api/auth/me", headers={"Cookie": cookie_hdr})
            self.assertEqual(st_me, 200)
            self.assertTrue(me_data["authenticated"])
            self.assertEqual(me_data["username"], "FT")

            st, cfg = _http_json(f"{self.base_url}/api/system/config", headers={"Cookie": cookie_hdr})
            self.assertEqual(st, 200)
            raw_json = json.dumps(cfg)
            self.assertNotIn("SECRET_BRIDGE_PW", raw_json)
            self.assertNotIn("SECRET_SSH_PW", raw_json)
            self.assertNotIn("SECRET_FB_PW", raw_json)
            self.assertNotIn("SECRET_WIN_PW", raw_json)
            self.assertEqual(cfg["settings"]["web_admin"]["password"], "")
            self.assertTrue(cfg["settings"]["web_admin"]["has_password"])
            self.assertTrue(cfg["settings"]["ssh"]["has_password"])
            self.assertTrue(cfg["settings"]["bridge"]["has_password"])

            st_out, out_data = _http_json(f"{self.base_url}/api/auth/logout", method="POST", body={}, headers={"Cookie": cookie_hdr})
            self.assertEqual(st_out, 200)
            self.assertFalse(out_data["authenticated"])
            st_after, _ = _http_json(f"{self.base_url}/api/system/config", headers={"Cookie": cookie_hdr})
            self.assertEqual(st_after, 401)

    def test_admin_login_wrong_password_and_password_change_hashed(self):
        tmp_cfg_path = self.tmp_dir / "config.json"
        from copy import deepcopy
        from module.local_config import DEFAULT_SETTINGS

        cfg_data = deepcopy(DEFAULT_SETTINGS)
        tmp_cfg_path.write_text(json.dumps(cfg_data, indent=2), encoding="utf-8")

        with patch("module.config.CONFIG_PATH", tmp_cfg_path), patch(
            "module.config.LOCAL_SETTINGS", cfg_data
        ), patch("module.web_handlers_system.m_config.CONFIG_PATH", tmp_cfg_path), patch(
            "module.web_handlers_system.m_config.LOCAL_SETTINGS", cfg_data
        ), patch("module.web_server.m_config.LOCAL_SETTINGS", cfg_data):
            st_bad, _ = _http_json(
                f"{self.base_url}/api/auth/login",
                method="POST",
                body={"username": "FT", "password": "wrong"},
            )
            self.assertEqual(st_bad, 401)

            st_ok, _, hdrs = _http_json_with_headers(
                f"{self.base_url}/api/auth/login",
                method="POST",
                body={"username": "FT", "password": "123"},
            )
            self.assertEqual(st_ok, 200)
            cookie_hdr = hdrs.get("Set-Cookie", "").split(";", 1)[0]

            st_upd, upd_res = _http_json(
                f"{self.base_url}/api/system/config",
                method="PUT",
                body={"settings": {"web_admin": {"username": "FT", "password": "NewStrongPassword!99"}}},
                headers={"Cookie": cookie_hdr},
            )
            self.assertEqual(st_upd, 200)
            self.assertTrue(upd_res["ok"])
            self.assertEqual(upd_res["settings"]["web_admin"]["password"], "")

            persisted = json.loads(tmp_cfg_path.read_text(encoding="utf-8"))
            stored_pw = persisted["web_admin"]["password"]
            self.assertTrue(stored_pw.startswith("pbkdf2_sha256$"), msg=stored_pw)
            self.assertNotIn("NewStrongPassword!99", stored_pw)

            # Old password must fail and new password must succeed
            st_old, _ = _http_json(
                f"{self.base_url}/api/auth/login",
                method="POST",
                body={"username": "FT", "password": "123"},
            )
            self.assertEqual(st_old, 401)
            st_new, new_res = _http_json(
                f"{self.base_url}/api/auth/login",
                method="POST",
                body={"username": "FT", "password": "NewStrongPassword!99"},
            )
            self.assertEqual(st_new, 200)
            self.assertTrue(new_res["authenticated"])

    def test_public_lan_health_reports_lan_urls_and_local_privilege(self):
        pub_srv = create_web_server("127.0.0.1", 0, static_dir=self.static_dir, lan_mode=False, public_lan=True)
        pub_port = pub_srv.server_address[1]
        t = threading.Thread(target=pub_srv.serve_forever, daemon=True)
        t.start()
        try:
            st, health = _http_json(f"http://127.0.0.1:{pub_port}/api/health")
            self.assertEqual(st, 200)
            self.assertTrue(health["public_lan"])
            self.assertTrue(health["client_is_local"])
            self.assertFalse(health["lan_mode"])
            self.assertIsInstance(health["lan_urls"], list)
        finally:
            pub_srv.shutdown()
            pub_srv.server_close()

    def test_lan_mode_blocks_local_os_endpoints(self):
        lan_srv = create_web_server("127.0.0.1", 0, static_dir=self.static_dir, lan_mode=True)
        lan_port = lan_srv.server_address[1]
        t = threading.Thread(target=lan_srv.serve_forever, daemon=True)
        t.start()
        try:
            url = f"http://127.0.0.1:{lan_port}"
            st1, _ = _http_json(f"{url}/api/system/pick-path", method="POST", body={"mode": "folder"})
            st2, _ = _http_json(f"{url}/api/system/clipboard")
            st3, _ = _http_json(f"{url}/api/reports/open-explorer", method="POST", body={"path": str(self.reports_dir)})
            self.assertEqual(st1, 403)
            self.assertEqual(st2, 403)
            self.assertEqual(st3, 403)
        finally:
            lan_srv.shutdown()
            lan_srv.server_close()

    def test_reports_list_read_and_traversal_blocked(self):
        unit = self.reports_dir / "P61070-001_TESTSN"
        unit.mkdir()
        (unit / "FW_TESTSN.txt").write_text("LINE1\nLINE2\n", encoding="utf-8")

        with patch("module.web_handlers_reports.get_default_reports_dir", return_value=str(self.reports_dir)):
            st, lst = _http_json(f"{self.base_url}/api/reports")
            self.assertEqual(st, 200)
            self.assertEqual(len(lst["folders"]), 1)
            self.assertEqual(lst["folders"][0]["name"], "P61070-001_TESTSN")

            q = urllib.parse.urlencode({"folder": "P61070-001_TESTSN", "file": "FW_TESTSN.txt"})
            st, rd = _http_json(f"{self.base_url}/api/reports/read?{q}")
            self.assertEqual(st, 200)
            self.assertEqual(rd["lines"], 2)
            self.assertIn("LINE1", rd["content"])

            bad_q = urllib.parse.urlencode({"folder": "..", "file": "config.json"})
            st_bad, _ = _http_json(f"{self.base_url}/api/reports/read?{bad_q}")
            self.assertEqual(st_bad, 403)

            # P0 #1: Hidden dotfiles and dotdirs must never be listed or read
            (self.reports_dir / ".mes_session.json").write_text('{"token":"SECRET"}', encoding="utf-8")
            hidden_dir = self.reports_dir / ".hidden"
            hidden_dir.mkdir()
            (hidden_dir / "secret.txt").write_text("SECRET", encoding="utf-8")
            (unit / ".secret.json").write_text('{"k":"v"}', encoding="utf-8")

            st_lst, lst2 = _http_json(f"{self.base_url}/api/reports")
            self.assertEqual(st_lst, 200)
            self.assertEqual(lst2["root_files"], [])
            self.assertEqual([f["name"] for f in lst2["folders"]], ["P61070-001_TESTSN"])
            self.assertEqual([f["name"] for f in lst2["folders"][0]["files"]], ["FW_TESTSN.txt"])

            for bad_params in (
                {"file": ".mes_session.json"},
                {"folder": ".hidden", "file": "secret.txt"},
                {"folder": "P61070-001_TESTSN", "file": ".secret.json"},
            ):
                st_h, _ = _http_json(f"{self.base_url}/api/reports/read?{urllib.parse.urlencode(bad_params)}")
                self.assertEqual(st_h, 403, msg=f"Expected 403 for {bad_params}")

    def test_reports_download_single_and_batch_zip_and_dotfile_blocked(self):
        import io
        import zipfile

        unit_a = self.reports_dir / "UNIT_A"
        unit_b = self.reports_dir / "UNIT_B"
        hidden_dir = self.reports_dir / ".hidden_dl"
        unit_a.mkdir()
        unit_b.mkdir()
        hidden_dir.mkdir()
        (unit_a / "FW_A.txt").write_bytes(b"FW_DATA_A\r\n")
        (unit_a / "VPD_A.txt").write_bytes(b"VPD_DATA_A\r\n")
        (unit_a / ".secret.txt").write_bytes(b"MUST_NOT_LEAK")
        (unit_b / "FW_B.txt").write_bytes(b"FW_DATA_B\r\n")
        (hidden_dir / "x.txt").write_bytes(b"SECRET")

        with patch("module.web_handlers_reports.get_default_reports_dir", return_value=str(self.reports_dir)):
            # Single folder ZIP
            q = urllib.parse.urlencode({"folder": "UNIT_A"})
            with urllib.request.urlopen(f"{self.base_url}/api/reports/download?{q}", timeout=10) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("Content-Type"), "application/zip")
                self.assertIn("UNIT_A.zip", resp.headers.get("Content-Disposition", ""))
                raw_zip = resp.read()
            with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
                names = set(zf.namelist())
                self.assertEqual(names, {"UNIT_A/FW_A.txt", "UNIT_A/VPD_A.txt"})
                self.assertEqual(zf.read("UNIT_A/FW_A.txt"), b"FW_DATA_A\r\n")

            # Batch multi-folder ZIP
            req = urllib.request.Request(
                f"{self.base_url}/api/reports/download-batch",
                data=json.dumps({"folders": ["UNIT_A", "UNIT_B", "UNIT_A"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("Content-Type"), "application/zip")
                batch_zip = resp.read()
            with zipfile.ZipFile(io.BytesIO(batch_zip)) as zf:
                names = set(zf.namelist())
                self.assertEqual(names, {"UNIT_A/FW_A.txt", "UNIT_A/VPD_A.txt", "UNIT_B/FW_B.txt"})

            # Traversal and dotfiles must be rejected with 403
            for bad_folder in (".hidden_dl", "..", "../UNIT_A"):
                bad_q = urllib.parse.urlencode({"folder": bad_folder})
                st_bad, _ = _http_json(f"{self.base_url}/api/reports/download?{bad_q}")
                self.assertEqual(st_bad, 403, msg=f"Expected 403 for {bad_folder}")
                st_bad_b, _ = _http_json(
                    f"{self.base_url}/api/reports/download-batch",
                    method="POST",
                    body={"folders": ["UNIT_A", bad_folder]},
                )
                self.assertEqual(st_bad_b, 403, msg=f"Expected 403 batch for {bad_folder}")

    def test_verify_sample_structured_match_and_diff(self):
        gen = self.tmp_dir / "gen"
        smp = self.tmp_dir / "smp"
        gen.mkdir()
        smp.mkdir()
        (gen / "FW_SN1.txt").write_bytes(b"hello\r\nworld")
        (smp / "FW.txt").write_bytes(b"hello\r\nworld")

        st, res_ok = _http_json(f"{self.base_url}/api/reports/verify-sample", method="POST", body={"generated_dir": str(gen), "sample_dir": str(smp)})
        self.assertEqual(st, 200)
        self.assertTrue(res_ok["all_matched"])
        self.assertEqual(res_ok["matched_files"], 1)

        (smp / "FW.txt").write_bytes(b"hello\r\nDIFFERENT")
        st, res_bad = _http_json(f"{self.base_url}/api/reports/verify-sample", method="POST", body={"generated_dir": str(gen), "sample_dir": str(smp)})
        self.assertEqual(st, 200)
        self.assertFalse(res_bad["all_matched"])
        self.assertTrue(any("DIFFERENT" in ln for ln in res_bad["files"][0]["diff_lines"]))

    def test_local_extract_job_and_sse(self):
        fake_res = {
            "sn": "TESTSN01",
            "unit_type": "IO",
            "controller": "ctrla",
            "status": "SUCCESS",
            "error": None,
            "warnings": [],
            "out_dir": str(self.reports_dir / "TESTSN01"),
            "paths": [str(self.reports_dir / "TESTSN01" / "FW_TESTSN01.txt")],
            "cycle_time": "1m 10s",
            "metadata": {},
        }
        with patch("module.web_handlers_work.m_wf.process_single_extraction", return_value=fake_res):
            st, start = _http_json(f"{self.base_url}/api/local/extract", method="POST", body={"input_dir": str(self.tmp_dir), "target_sn": "TESTSN01"})
            self.assertEqual(st, 202)
            job_id = start["job_id"]
            events = _read_sse_events(f"{self.base_url}/api/jobs/{job_id}/events")
            self.assertTrue(any(ev_type == "done" for ev_type, _ in events))
            done_ev = next(payload for ev_type, payload in events if ev_type == "done")
            self.assertEqual(done_ev["data"]["status"], "completed")
            self.assertEqual(done_ev["data"]["result"]["result"]["sn"], "TESTSN01")

    def test_remote_search_and_fleet_scan_mocked(self):
        with patch("module.remote_fetcher.SshLogService", _FakeSshService), patch(
            "module.web_handlers_work.should_use_bridge", return_value=False
        ), patch("module.fleet_engine._resolve_fleet_bridge_mode", return_value=False):
            st, sr = _http_json(f"{self.base_url}/api/remote/search", method="POST", body={"ip": "116.174", "sn": "1VAD4YB005"})
            self.assertEqual(st, 200)
            self.assertEqual(sr["host"], "172.19.116.174")
            self.assertEqual(len(sr["items"][0]["entries"]), 1)
            self.assertEqual(sr["items"][0]["hidden_count"], 1)

            st, fstart = _http_json(f"{self.base_url}/api/fleet/scan", method="POST", body={"scope": "116.174", "sn": "1VAD4YB005"})
            self.assertEqual(st, 202)
            events = _read_sse_events(f"{self.base_url}/api/jobs/{fstart['job_id']}/events")
            done_ev = next(payload for ev_type, payload in events if ev_type == "done")
            self.assertEqual(done_ev["data"]["status"], "completed")
            self.assertEqual(done_ev["data"]["result"]["total_hosts"], 1)
            self.assertEqual(len(done_ev["data"]["result"]["items"][0]["hits"]), 1)

    def test_static_spa_serving(self):
        with urllib.request.urlopen(f"{self.base_url}/", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("OK", resp.read().decode("utf-8"))
        with urllib.request.urlopen(f"{self.base_url}/fleet-scan", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("OK", resp.read().decode("utf-8"))

    def test_remote_batch_search_multi_row_and_dedup_hosts(self):
        queried = []

        class _MultiHostFakeSsh(_FakeSshService):
            def __init__(self, host, *args, **kwargs):
                super().__init__(host, **kwargs)
                self._host = host

            def connect(self):
                if self._host.endswith(".190"):
                    raise ConnectionError("Station offline")

            def find_matching_entries(self, remote_path, sn):
                queried.append((self._host, sn))
                return super().find_matching_entries(remote_path, sn)

        with patch("module.remote_fetcher.SshLogService", _MultiHostFakeSsh), patch(
            "module.fleet_engine._resolve_fleet_bridge_mode", return_value=False
        ):
            st, start = _http_json(
                f"{self.base_url}/api/remote/batch-search",
                method="POST",
                body={
                    "targets": [
                        {"row_id": "r1", "ip": "188 ~ 189", "sn": "1VAD4YB005"},
                        {"row_id": "r2", "ip": "189, 190", "sn": "1VAD4YB006"},
                    ]
                },
            )
            self.assertEqual(st, 202)
            events = _read_sse_events(f"{self.base_url}/api/jobs/{start['job_id']}/events")
            done_ev = next(payload for ev_type, payload in events if ev_type == "done")
            self.assertEqual(done_ev["data"]["status"], "completed")
            res = done_ev["data"]["result"]
            self.assertEqual(res["total_hosts"], 3)
            self.assertEqual(res["ok_hosts"], 2)
            self.assertEqual(res["failed_hosts"], 1)
            hosts = {b["host"]: b for b in res["hosts"]}
            self.assertEqual(hosts["172.19.116.189"]["row_ids"], ["r1", "r2"])
            self.assertEqual([it["sn"] for it in hosts["172.19.116.189"]["items"]], ["1VAD4YB005", "1VAD4YB006"])
            self.assertIn("Station offline", hosts["172.19.116.190"]["error"])
            self.assertEqual(len([q for q in queried if q[0] == "172.19.116.189"]), 2)

    def test_remote_extract_multi_host_selections(self):
        fake_entry = {
            "name": "rbod_fin2_test_uut0_SN1_20261106-120000",
            "remote_path": "/CTP/logs/test/rbod_fin2_test_uut0_SN1_20261106-120000",
            "mtime_epoch": 1793966400.0,
            "entry_type": "dir",
            "test_result": "PASS",
            "start_time_epoch": 1793966400.0,
        }

        def _fake_exec(_svc, host, sn_q, _entries, **_kw):
            return [{
                "sn": sn_q,
                "source_target": host,
                "unit_type": "IO",
                "controller": "ctrla",
                "status": "SUCCESS",
                "error": "",
                "warnings": [],
                "out_dir": str(self.reports_dir / sn_q),
                "paths": [],
                "cycle_time": "1m",
                "metadata": {},
            }]

        tmp_history = self.tmp_dir / "recent_history.json"
        with patch("module.remote_fetcher.SshLogService", _FakeSshService), patch(
            "module.web_handlers_work.should_use_bridge", return_value=False
        ), patch("module.fleet_engine._resolve_fleet_bridge_mode", return_value=False), patch(
            "module.web_handlers_work.m_remote_wf.execute_remote_entries", side_effect=_fake_exec
        ), patch("module.web_handlers_work.m_config.HISTORY_FILE", tmp_history):
            st, start = _http_json(
                f"{self.base_url}/api/remote/extract",
                method="POST",
                body={
                    "output_dir": str(self.reports_dir),
                    "host_selections": [
                        {"ip": "188", "selections": [{"sn": "SN1", "entries": [fake_entry]}]},
                        {"ip": "189", "selections": [{"sn": "SN2", "entries": [fake_entry]}]},
                    ],
                },
            )
            self.assertEqual(st, 202)
            events = _read_sse_events(f"{self.base_url}/api/jobs/{start['job_id']}/events")
            done_ev = next(payload for ev_type, payload in events if ev_type == "done")
            self.assertEqual(done_ev["data"]["status"], "completed")
            results = done_ev["data"]["result"]["results"]
            self.assertEqual([(r["source_target"], r["sn"]) for r in results], [
                ("172.19.116.188", "SN1"),
                ("172.19.116.189", "SN2"),
            ])

    def test_default_entrypoint_launches_web_mode(self):
        import sys
        import extract_mfg_logs as app

        cli_ui_path = Path(app.__file__).resolve().parent / "module" / "cli_ui.py"
        self.assertFalse(cli_ui_path.exists(), "module/cli_ui.py should be retired")
        with patch.object(sys, "argv", ["extract_mfg_logs.py", "--no-browser", "--port", "8799"]), patch(
            "module.web_server.run_web_server"
        ) as mock_run:
            app.main()
            mock_run.assert_called_once_with(
                port=8799,
                open_browser=False,
                lan_mode=False,
                public_lan=None,
                app_version=app.APP_VERSION,
            )

    def test_mes_api_permissions_and_resolve(self):
        import base64
        tok = (
            base64.urlsafe_b64encode(b'{"alg":"HS256"}').decode("ascii").rstrip("=")
            + "."
            + base64.urlsafe_b64encode(json.dumps({"user_account": "MES_ADMIN"}).encode("utf-8")).decode("ascii").rstrip("=")
            + ".sig"
        )

        def fake_http(method, path, **_kwargs):
            if path == "/api/platform-user/platform/sso/login":
                return 200, {"code": 200, "data": {"accessToken": tok}}
            if path == "/api/cloudmes-mes/snMaster/getSnMasterProcess":
                return 200, {"code": 200, "data": {"sn": "1VAD4ZB02F"}}
            if path == "/api/cloudmes-report-mes/equipmentRecord/pageTestRecordLists":
                return 200, {
                    "code": 200,
                    "data": {
                        "list": [
                            {
                                "loc": "vnmctp116188",
                                "processCode": "FIN2",
                                "testResult": "PASS",
                                "testEndDate": "2026-12-19 10:00:00",
                            }
                        ]
                    },
                }
            return 200, {"code": 200}

        lan_srv = create_web_server(
            "127.0.0.1",
            0,
            static_dir=self.static_dir,
            lan_mode=True,
            mes_session_path=self.tmp_dir / ".lan_mes_session.json",
        )
        lan_srv.mes._http_requester = fake_http
        lan_port = lan_srv.server_address[1]
        lan_url = f"http://127.0.0.1:{lan_port}"
        t = threading.Thread(target=lan_srv.serve_forever, daemon=True)
        t.start()
        try:
            # LAN viewer cannot login/logout MES
            st_st, st_data = _http_json(f"{lan_url}/api/mes/status")
            self.assertEqual(st_st, 200)
            self.assertFalse(st_data["can_manage"])
            st_blk_in, _ = _http_json(f"{lan_url}/api/mes/login", method="POST", body={"username": "u", "password": "p"})
            st_blk_out, _ = _http_json(f"{lan_url}/api/mes/logout", method="POST", body={})
            self.assertEqual(st_blk_in, 401)
            self.assertEqual(st_blk_out, 401)

            # Admin login unlocks MES login
            fake_settings = {"web_admin": {"username": "FT", "password": "123", "public_lan": True, "port": 8765}}
            with patch("module.web_server.m_config.LOCAL_SETTINGS", fake_settings):
                st_adm, _, adm_hdrs = _http_json_with_headers(
                    f"{lan_url}/api/auth/login", method="POST", body={"username": "FT", "password": "123"}
                )
                self.assertEqual(st_adm, 200)
                cookie_hdr = adm_hdrs.get("Set-Cookie", "").split(";", 1)[0]

                st_in, in_data = _http_json(
                    f"{lan_url}/api/mes/login",
                    method="POST",
                    body={"username": "mesu", "password": "SECRET_MES_PASSWORD", "login_method": "SSO"},
                    headers={"Cookie": cookie_hdr},
                )
                self.assertEqual(st_in, 200)
                self.assertTrue(in_data["logged_in"])
                self.assertEqual(in_data["account"], "MES_ADMIN")
                self.assertNotIn("SECRET_MES_PASSWORD", json.dumps(in_data))
                self.assertNotIn(tok, json.dumps(in_data))

            # Any LAN viewer can now resolve SN using host's active MES session
            st_res, res_data = _http_json(f"{lan_url}/api/mes/resolve", method="POST", body={"sns": "1VAD4ZB02F"})
            self.assertEqual(st_res, 200)
            self.assertEqual(res_data["ok_count"], 1)
            self.assertEqual(res_data["items"][0]["ip"], "172.19.116.188")
        finally:
            lan_srv.shutdown()
            lan_srv.server_close()

    def test_remote_batch_search_blank_ip_uses_mes_resolve(self):
        def fake_resolve_batch(sns, **_kwargs):
            on_progress = _kwargs.get("on_progress")
            out = []
            for idx, sn in enumerate(sns, start=1):
                if sn == "SN_OK":
                    item = {
                        "sn": sn, "canonical_sn": sn, "ok": True,
                        "test_host": "vnmctp116188", "ip": "172.19.116.188",
                        "process_code": "FIN2", "test_result": "PASS",
                        "test_end_date": "2026-12-19 10:00:00",
                        "product_no": "P61070-001", "zip_file_name": "",
                        "source": "test_record", "fallback_note": "",
                        "candidates": [], "error": "",
                    }
                else:
                    item = {
                        "sn": sn, "canonical_sn": sn, "ok": False,
                        "test_host": "", "ip": "", "process_code": "",
                        "test_result": "", "test_end_date": "",
                        "product_no": "", "zip_file_name": "",
                        "source": "", "fallback_note": "",
                        "candidates": [], "error": "Not found on MES",
                    }
                if on_progress:
                    on_progress(idx, len(sns), item)
                out.append(item)
            return out

        self.srv.mes._token = "FAKE_TOK"
        with patch.object(self.srv.mes, "resolve_sn_batch", side_effect=fake_resolve_batch), patch(
            "module.remote_fetcher.SshLogService", _FakeSshService
        ), patch("module.fleet_engine._resolve_fleet_bridge_mode", return_value=False):
            st, start = _http_json(
                f"{self.base_url}/api/remote/batch-search",
                method="POST",
                body={"targets": [{"row_id": "r1", "ip": "", "sn": "SN_OK, SN_MISS"}]},
            )
            self.assertEqual(st, 202)
            events = _read_sse_events(f"{self.base_url}/api/jobs/{start['job_id']}/events")
            phases = [p.get("data", {}).get("phase") for t, p in events if t == "progress"]
            self.assertIn("mes_resolve", phases)
            self.assertIn("search", phases)
            done_ev = next(payload for ev_type, payload in events if ev_type == "done")
            self.assertEqual(done_ev["data"]["status"], "completed")
            res = done_ev["data"]["result"]
            self.assertEqual(res["total_hosts"], 1)
            self.assertEqual(res["hosts"][0]["host"], "172.19.116.188")
            self.assertEqual(res["hosts"][0]["mes_info"]["SN_OK"]["test_host"], "vnmctp116188")
            self.assertEqual(len(res["mes_errors"]), 1)
            self.assertEqual(res["mes_errors"][0]["sn"], "SN_MISS")

    def test_cli_mes_auto_groups_hosts_and_runs_extraction(self):
        import sys
        import extract_mfg_logs as app

        class _FakeMes:
            def resolve_sn_batch(self, sns, **_kwargs):
                return [
                    {"sn": "SN1", "ok": True, "test_host": "vnmctp116188", "ip": "172.19.116.188", "process_code": "FIN2", "test_result": "PASS", "test_end_date": "2026-12-19 10:00:00", "fallback_note": ""},
                    {"sn": "SN2", "ok": True, "test_host": "vnmctp116188", "ip": "172.19.116.188", "process_code": "CTO", "test_result": "PASS", "test_end_date": "2026-12-19 11:00:00", "fallback_note": ""},
                ]

        with patch.object(sys, "argv", ["extract_mfg_logs.py", "--sn", "SN1,SN2", "--mes-auto", "--latest", "1"]), patch(
            "extract_mfg_logs._ensure_cli_mes_session", return_value=_FakeMes()
        ), patch(
            "extract_mfg_logs.process_remote_extraction",
            return_value=[{"status": "SUCCESS", "out_dir": str(self.reports_dir)}],
        ) as mock_ext:
            app.main()
            mock_ext.assert_called_once()
            self.assertEqual(mock_ext.call_args.kwargs["raw_ip"], "172.19.116.188")
            self.assertEqual(mock_ext.call_args.kwargs["raw_sn"], "SN1,SN2")

    def test_remote_batch_search_ip_only_recent_and_bridge_guard(self):
        class _RecentFakeSsh(_FakeSshService):
            def find_recent_entries(self, _remote_path, limit=10, stages=None, **_kwargs):
                now = time.time()
                return [
                    RemoteLogEntry(
                        name=f"rbod_fin2_test_uut0_P61070-001_SNRECENT{i}_20261219-10000{i}",
                        remote_path=f"/CTP/logs/test/rbod_fin2_SNRECENT{i}",
                        mtime_epoch=now - i * 30,
                        entry_type="dir",
                        test_result="PASS",
                    )
                    for i in range(limit)
                ], "/CTP/logs/test"

        # 1) Too many hosts with blank SN must be blocked (HTTP 400) to avoid Bridge overflow
        st_blk, blk_data = _http_json(
            f"{self.base_url}/api/remote/batch-search",
            method="POST",
            body={"targets": [{"row_id": "r1", "ip": "172 ~ 190", "sn": ""}], "recent_limit": 10},
        )
        self.assertEqual(st_blk, 400)
        self.assertIn("Bridge", blk_data["error"])

        # 2) Valid single host IP-only scan returns up to recent_limit newest entries with sn == "*"
        with patch("module.remote_fetcher.SshLogService", _RecentFakeSsh), patch(
            "module.fleet_engine._resolve_fleet_bridge_mode", return_value=True
        ):
            st, start = _http_json(
                f"{self.base_url}/api/remote/batch-search",
                method="POST",
                body={"targets": [{"row_id": "r1", "ip": "188", "sn": ""}], "recent_limit": 5},
            )
            self.assertEqual(st, 202)
            events = _read_sse_events(f"{self.base_url}/api/jobs/{start['job_id']}/events")
            done_ev = next(payload for ev_type, payload in events if ev_type == "done")
            self.assertEqual(done_ev["data"]["status"], "completed")
            res = done_ev["data"]["result"]
            self.assertEqual(res["recent_limit"], 5)
            self.assertEqual(res["total_hosts"], 1)
            item = res["hosts"][0]["items"][0]
            self.assertEqual(item["sn"], "*")
            self.assertEqual(len(item["entries"]), 5)


if __name__ == "__main__":
    unittest.main()
