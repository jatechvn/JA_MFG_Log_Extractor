# -*- coding: utf-8 -*-
"""Unit tests for CloudMES client, hostname->IP parsing, session persistence & CDP helpers."""

import base64
import json
import os
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from module.ip_utils import parse_testhost_to_ip
from module.mes_browser import _encode_ws_frame, _parse_ws_frame, extract_credentials_from_cdp_message
from module.mes_client import MesSessionManager, _default_ssl_context, decode_jwt_account


def _make_fake_jwt(payload: dict) -> str:
    hdr = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode("ascii").rstrip("=")
    bdy = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii").rstrip("=")
    return f"{hdr}.{bdy}.fakesig"


class TestHostToIpMapping(unittest.TestCase):
    def test_factory_hostnames_and_ipv4(self):
        self.assertEqual(parse_testhost_to_ip("vnmctp116188", ip_prefix="172.19"), "172.19.116.188")
        self.assertEqual(parse_testhost_to_ip("VNMCTP116188", ip_prefix="172.19"), "172.19.116.188")
        self.assertEqual(parse_testhost_to_ip("vnmctp188", ip_prefix="172.19"), "172.19.116.188")
        self.assertEqual(parse_testhost_to_ip("fvnmbft11611", ip_prefix="172.19"), "172.19.116.11")
        self.assertEqual(parse_testhost_to_ip("fvnmbft01", ip_prefix="172.19"), "172.19.116.11")
        self.assertEqual(parse_testhost_to_ip("fvnmbft07", ip_prefix="172.19"), "172.19.116.17")
        self.assertEqual(parse_testhost_to_ip("fvnmbft11", ip_prefix="172.19"), "172.19.116.21")
        self.assertEqual(parse_testhost_to_ip("fvnmbft45", ip_prefix="172.19"), "172.19.116.55")
        self.assertEqual(parse_testhost_to_ip("bft25", ip_prefix="172.19"), "172.19.116.35")
        self.assertEqual(parse_testhost_to_ip("vnmctp11699", ip_prefix="172.19"), "172.19.116.99")
        self.assertEqual(parse_testhost_to_ip("172.19.116.174", ip_prefix="172.19"), "172.19.116.174")
        self.assertEqual(
            parse_testhost_to_ip(r"\\172.19.116.188\CTP\logs\test\a.zip", ip_prefix="172.19"),
            "172.19.116.188",
        )
        self.assertEqual(parse_testhost_to_ip("116.188", ip_prefix="172.19"), "172.19.116.188")
        self.assertIsNone(parse_testhost_to_ip("invalid-host", ip_prefix="172.19"))
        self.assertIsNone(parse_testhost_to_ip("", ip_prefix="172.19"))


class TestMesClientAndSelection(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.session_path = Path(self._tmp.name) / ".mes_session.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_jwt_account_decode(self):
        tok = _make_fake_jwt({"user_account": "V0912345", "sub": "fallback"})
        self.assertEqual(decode_jwt_account(tok), "V0912345")
        self.assertEqual(decode_jwt_account("bearer " + tok), "V0912345")
        self.assertEqual(decode_jwt_account("not-a-jwt"), "")

    def test_login_persistence_redaction_and_auto_relogin_on_401(self):
        calls = []
        tok1 = _make_fake_jwt({"user_account": "FT_USER_1"})
        tok2 = _make_fake_jwt({"user_account": "FT_USER_1"})
        record_calls = {"n": 0}

        def fake_http(method, path, query=None, json_body=None, headers=None, **_kwargs):
            calls.append((method, path, headers.get("Authorization", "")))
            if path == "/api/platform-user/platform/sso/login":
                if json_body.get("account") == "ft" and json_body.get("password") == "SUPER_SECRET_PW":
                    tok = tok1 if record_calls["n"] == 0 else tok2
                    return 200, {"code": 200, "data": {"accessToken": tok}}
                return 401, {"code": 401, "msg": "Bad creds"}
            if path == "/api/cloudmes-mes/snMaster/getSnMasterProcess":
                return 200, {"code": 200, "data": {"sn": "1VAD4ZB02F", "productNo": "P61070-001"}}
            if path == "/api/cloudmes-report-mes/equipmentRecord/pageTestRecordLists":
                record_calls["n"] += 1
                if record_calls["n"] == 1:
                    # Simulate expired token on first query
                    return 401, {"code": 401, "msg": "Token expired"}
                return 200, {
                    "code": 200,
                    "data": {
                        "list": [
                            {
                                "sn": "1VAD4ZB02F",
                                "loc": "vnmctp116188",
                                "processCode": "FIN2",
                                "testResult": "PASS",
                                "testEndDate": "2026-12-19 10:00:00",
                            }
                        ]
                    },
                }
            if path == "/api/platform-user/platform/logout":
                return 200, {"code": 200}
            return 404, {"code": 404}

        mes = MesSessionManager(session_path=self.session_path, http_requester=fake_http)
        st = mes.login("ft", "SUPER_SECRET_PW", login_method="SSO", remember_password=True, auto_login=True)
        self.assertTrue(st["logged_in"])
        self.assertEqual(st["account"], "FT_USER_1")
        self.assertTrue(st["has_saved_password"])
        self.assertNotIn("SUPER_SECRET_PW", json.dumps(st))
        self.assertNotIn(tok1, json.dumps(st))

        raw_disk = self.session_path.read_text(encoding="utf-8")
        disk_obj = json.loads(raw_disk)
        self.assertNotIn("SUPER_SECRET_PW", raw_disk)
        self.assertNotIn(tok1, raw_disk)
        self.assertNotIn("CloudMES-token=", raw_disk)
        self.assertNotIn("token", disk_obj)
        self.assertNotIn("cookie", disk_obj)
        self.assertTrue(disk_obj.get("token_enc"))
        self.assertTrue(disk_obj.get("cookie_enc"))

        # Reload from disk and verify silent auto-relogin triggers on 401
        mes2 = MesSessionManager(session_path=self.session_path, http_requester=fake_http)
        res = mes2.resolve_sn_test_host("1VAD4ZB02F", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"])
        self.assertTrue(res["ok"])
        self.assertEqual(res["ip"], "172.19.116.188")
        self.assertEqual(res["test_host"], "vnmctp116188")
        self.assertEqual(sum(1 for _, p, _ in calls if p == "/api/platform-user/platform/sso/login"), 2)

        out = mes2.logout(clear_saved_password=True)
        self.assertFalse(out["logged_in"])
        self.assertFalse(out["has_saved_password"])

    def test_selection_prioritizes_latest_pass_and_stage_then_fallbacks(self):
        tok = _make_fake_jwt({"user_account": "FT"})
        state = {"records": [], "sn_process": []}

        def fake_http(method, path, **_kwargs):
            if path == "/api/cloudmes-mes/snMaster/getSnMasterProcess":
                return 200, {"code": 200, "data": {"sn": "SN1"}}
            if path == "/api/cloudmes-report-mes/equipmentRecord/pageTestRecordLists":
                return 200, {"code": 200, "data": {"list": state["records"]}}
            if path == "/api/cloudmes-report-mes/snProcess/querySnProcessDetailPageList":
                return 200, {"code": 200, "data": {"list": state["sn_process"]}}
            return 200, {"code": 200}

        mes = MesSessionManager(session_path=self.session_path, http_requester=fake_http)
        mes._token = tok

        # Case 1: PASS 10:00 (.188) vs FAIL 11:00 (.189) -> must pick PASS (.188)
        state["records"] = [
            {"loc": "vnmctp116189", "processCode": "FIN2", "testResult": "FAIL", "testEndDate": "2026-12-19 11:00:00"},
            {"loc": "vnmctp116188", "processCode": "FIN2", "testResult": "PASS", "testEndDate": "2026-12-19 10:00:00"},
        ]
        r1 = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertEqual(r1["ip"], "172.19.116.188")
        self.assertEqual(r1["test_result"], "PASS")
        self.assertEqual(r1["fallback_note"], "")

        # Case 2: PASS 10:00 (.188) vs PASS 12:00 (.190) -> must pick newest PASS (.190)
        state["records"].append(
            {"loc": "vnmctp116190", "processCode": "FIN2", "testResult": "PASS", "testEndDate": "2026-12-19 12:00:00"}
        )
        r2 = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertEqual(r2["ip"], "172.19.116.190")

        # Case 3: FIN2 PASS 10:00 (.188) vs BFT PASS 11:00 (fvnmbft11611)
        state["records"] = [
            {"loc": "fvnmbft11611", "processCode": "BFT", "testResult": "PASS", "testEndDate": "2026-12-19 11:00:00"},
            {"loc": "vnmctp116188", "processCode": "FIN2", "testResult": "PASS", "testEndDate": "2026-12-19 10:00:00"},
        ]
        r3_stage = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertEqual(r3_stage["ip"], "172.19.116.188")
        r3_all = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=None, use_cache=False)
        self.assertEqual(r3_all["ip"], "172.19.116.11")

        # Case 4: Only FAIL records -> fallback with note
        state["records"] = [
            {"loc": "vnmctp116185", "processCode": "CTO", "testResult": "FAIL", "testEndDate": "2026-12-19 09:00:00"},
        ]
        r4 = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertTrue(r4["ok"])
        self.assertEqual(r4["ip"], "172.19.116.185")
        self.assertIn("PASS", r4["fallback_note"])

        # Case 5: Empty pageTestRecordLists -> fallback to snProcess
        state["records"] = []
        state["sn_process"] = [
            {"lineStation": "vnmctp116174", "currentProcessCode": "CTO", "result": "PASS", "operateDt": "2026-12-19 08:30:00"},
        ]
        r5 = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertTrue(r5["ok"])
        self.assertEqual(r5["ip"], "172.19.116.174")
        self.assertEqual(r5["source"], "sn_process")

        # Case 6 (P1 #4): Afternoon start-only run (14:00) MUST outrank morning ended run (08:00)
        state["records"] = [
            {"loc": "vnmctp116188", "processCode": "FIN2", "testResult": "PASS", "testEndDate": "2026-12-19 08:00:00"},
            {"loc": "vnmctp116190", "processCode": "FIN2", "testResult": "PASS", "testEndDate": "", "testStartDate": "2026-12-19 14:00:00"},
        ]
        r6 = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertEqual(r6["ip"], "172.19.116.190")
        self.assertEqual(r6["test_end_date"], "2026-12-19 14:00:00")
        self.assertIn("PASS", r6["matched_criteria"])

        # Case 7 (P1 #4): Newer FAIL run triggers latest_other_note while still choosing PASS
        state["records"] = [
            {"loc": "vnmctp116189", "processCode": "FIN2", "testResult": "FAIL", "testEndDate": "", "testStartDate": "2026-12-19 14:00:00"},
            {"loc": "vnmctp116188", "processCode": "FIN2", "testResult": "PASS", "testEndDate": "2026-12-19 10:00:00"},
        ]
        r7 = mes.resolve_sn_test_host("SN1", prefer_status="pass", prefer_stages=["rbod_fin2", "jbod_cto"], use_cache=False)
        self.assertEqual(r7["ip"], "172.19.116.188")
        self.assertIn("vnmctp116189", r7["latest_other_note"])
        self.assertIn("FAIL", r7["latest_other_note"])

    def test_tls_verified_by_default_and_legacy_session_migration(self):
        # P0 #2: Default SSL context must verify cert & hostname
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JA_MES_INSECURE_SSL", None)
            ctx = _default_ssl_context()
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(ctx.check_hostname)

        with patch.dict(os.environ, {"JA_MES_INSECURE_SSL": "1"}, clear=False):
            insecure_ctx = _default_ssl_context()
            self.assertEqual(insecure_ctx.verify_mode, ssl.CERT_NONE)
            self.assertFalse(insecure_ctx.check_hostname)

        # P0 #1: Legacy plaintext reports/.mes_session.json is migrated & deleted
        legacy_path = Path(self._tmp.name) / "legacy_reports" / ".mes_session.json"
        new_path = Path(self._tmp.name) / "local_app" / "mes_session.json"
        legacy_path.parent.mkdir(parents=True, exist_ok=True)
        tok = _make_fake_jwt({"user_account": "MIGRATED_USER"})
        legacy_path.write_text(
            json.dumps({"token": tok, "cookie": f"CloudMES-token={tok}", "account": "MIGRATED_USER"}),
            encoding="utf-8",
        )
        with patch("module.mes_client._legacy_reports_session_path", return_value=legacy_path), patch(
            "module.mes_client._default_mes_session_path", return_value=new_path
        ):
            migrated = MesSessionManager()
            self.assertFalse(legacy_path.exists(), "Legacy plaintext session file must be removed")
            self.assertTrue(new_path.is_file())
            new_raw = new_path.read_text(encoding="utf-8")
            self.assertNotIn(tok, new_raw)
            self.assertNotIn("CloudMES-token=", new_raw)
            st = migrated.get_status(verify=False)
            self.assertTrue(st["logged_in"])
            self.assertEqual(st["account"], "MIGRATED_USER")


class TestMesBrowserCdpHelpers(unittest.TestCase):
    def test_ws_frame_roundtrip_and_cdp_token_extraction(self):
        payload = json.dumps({"id": 1, "method": "Network.enable"}).encode("utf-8")
        frame = _encode_ws_frame(payload, opcode=0x1, mask=True)
        parsed = _parse_ws_frame(frame)
        self.assertIsNotNone(parsed)
        opcode, out_payload, consumed = parsed
        self.assertEqual(opcode, 0x1)
        self.assertEqual(out_payload, payload)
        self.assertEqual(consumed, len(frame))

        acc = {}
        # Cookie capture
        extract_credentials_from_cdp_message(
            {
                "id": 3,
                "result": {"cookies": [{"name": "CloudMES-token", "value": "COOKIE_TOK"}]},
            },
            acc,
        )
        self.assertEqual(acc["token"], "COOKIE_TOK")

        # Network request overrides with bearer + uuid + operation-id
        extract_credentials_from_cdp_message(
            {
                "method": "Network.requestWillBeSent",
                "params": {
                    "request": {
                        "url": "https://vncmes.ces.myfiinet.com/api/cloudmes-report-mes/equipmentRecord/pageTestRecordLists",
                        "headers": {
                            "Authorization": "bearer LIVE_JWT_TOK",
                            "uuid": "uuid-1234",
                            "operation-id": "op-9999",
                        },
                    }
                },
            },
            acc,
        )
        self.assertEqual(acc["token"], "LIVE_JWT_TOK")
        self.assertEqual(acc["uuid"], "uuid-1234")
        self.assertEqual(acc["operation_id"], "op-9999")


if __name__ == "__main__":
    unittest.main()
