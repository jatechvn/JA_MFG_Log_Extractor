"""Unit tests for parser_registry, remote filter resolution, and MSA 2070 import hygiene."""

import subprocess
import sys
import unittest

from module.parser_registry import MSA_FAMILY_PNS, SUPPORTED_PN_CATALOG, infer_unit_type_from_context
from module.remote_workflow import resolve_remote_filter_config, resolve_target_sns_for_entry


class ParserRegistryTests(unittest.TestCase):
    def test_catalog_contains_unique_part_numbers(self):
        pns = [entry["pn"] for entry in SUPPORTED_PN_CATALOG]
        self.assertEqual(len(pns), len(set(pns)))
        for pn in MSA_FAMILY_PNS:
            self.assertIn(pn, pns)

    def test_infer_unit_type_priority_order(self):
        self.assertEqual(infer_unit_type_from_context(target_sn="FVBTL0000E"), "Chassis 4U")
        self.assertEqual(
            infer_unit_type_from_context(folder_name="jbod_cto_test_uut0_11JVX_FTV0998648G00AH_20261001-010101"),
            "Fan 5U",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="jbod_cto_test_uut0_W47DG_SGFVN26418364D7_20261008-124933", target_sn="SGFVN26418364D7"),
            "Chassis 5U",
        )
        # S1H54/S1H55 must take priority over PSU even if SN starts with PM
        self.assertEqual(
            infer_unit_type_from_context(folder_name="jbod_cto_test_uut0_S1H55-62001_PM123_20261204-101318", target_sn="PM123"),
            "Chas S1H55",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="jbod_cto_test_uut0_S1H54-62001_1VAD59B008_20261204-101318", target_sn="1VAD59B008"),
            "Chas S1H54",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="rbod_fin2_test_uut0_P61070-001_1VAD4YB005_20260929-074944"),
            "IO P61070",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="rbod_fin2_test_uut0_P61071-001_1VAD4YB00Y_20260930-133654"),
            "IO P61071",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="rbod_fin2_test_uut0_P61073-001_1VAD4YB02B_20260929-150312"),
            "IO P61073",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="rbod_fin2_test_uut0_P71558-001_1VAD4YB02S_20261001-104119"),
            "IO P71558",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="rbod_fin2_test_uut0_S1H41-62001_1VAD4ZB004_20261106-170516"),
            "Chas S1H41",
        )
        self.assertEqual(
            infer_unit_type_from_context(folder_name="rbod_fin2_test_uut0_S3T80-62001_1VAD4ZB02Z_20261106-170339"),
            "Chas S3T80",
        )
        self.assertEqual(infer_unit_type_from_context(target_sn="PMV1104546G0016"), "PSU")
        self.assertEqual(infer_unit_type_from_context(target_sn="SGFVN2632836201"), "Chassis")
        self.assertEqual(infer_unit_type_from_context(target_sn="SAFVN262883610F"), "IO")

    def test_resolve_remote_filter_config_modes(self):
        stages, status, fallback = resolve_remote_filter_config()
        self.assertEqual(stages, ("rbod_fin2", "jbod_cto"))
        self.assertEqual(status, "PASS")
        self.assertTrue(fallback)

        stages_diag, status_diag, _ = resolve_remote_filter_config(diagnose=True)
        self.assertEqual(stages_diag, ("rbod_fin2", "jbod_cto"))
        self.assertIsNone(status_diag)

        self.assertEqual(resolve_remote_filter_config(all_logs=True), (None, None, False))

        exp_stages, exp_status, exp_fb = resolve_remote_filter_config(stages="fin2", status_filter="fail")
        self.assertEqual(exp_stages, ("rbod_fin2",))
        self.assertEqual(exp_status, "FAIL")
        self.assertFalse(exp_fb)

    def test_resolve_target_sns_for_entry(self):
        self.assertEqual(
            resolve_target_sns_for_entry("pkg", "1vad4yb005", lambda _: ["1VAD4YB005", "1VAD4YB00T"]),
            ["1VAD4YB005"],
        )
        self.assertEqual(
            resolve_target_sns_for_entry("pkg", "PARTIAL", lambda _: ["1VAD4YB005", "1VAD4YB00T"]),
            ["1VAD4YB005", "1VAD4YB00T"],
        )

    def test_msa2070_modules_import_in_isolation(self):
        modules = [
            "module.extract_p61070",
            "module.extract_p61071",
            "module.extract_p61073",
            "module.extract_p71558",
            "module.extract_s1h41",
            "module.extract_s1h42",
            "module.extract_s1h44",
            "module.extract_s1h47",
            "module.extract_s1h48",
            "module.extract_s3t80",
        ]
        for mod in modules:
            with self.subTest(module=mod):
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", f"import {mod}"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
