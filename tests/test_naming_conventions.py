import os
import tempfile
import unittest
from pathlib import Path

import extract_mfg_logs as app


class NamingConventionsTests(unittest.TestCase):
    def test_format_unit_folder_name_and_fallback(self):
        self.assertEqual(app.format_unit_folder_name("G1JNY", "SGFVN2646836208"), "G1JNY_SGFVN2646836208")
        self.assertEqual(app.format_unit_folder_name(" s1h41-62001 ", "1VAD4ZB004"), "S1H41-62001_1VAD4ZB004")
        self.assertEqual(app.format_unit_folder_name("pn:11jvx/rev", "FTV0998648G00AH"), "PN_11JVX_REV_FTV0998648G00AH")
        for blank_pn in ("", None, "-", " - ", "N/A", "n/a", "UNKNOWN", "none"):
            self.assertEqual(app.format_unit_folder_name(blank_pn, "SN123456"), "SN123456")

    def test_format_report_filename_all_kinds(self):
        sn = "SGFVN2646836208"
        self.assertEqual(app.format_report_filename("single", sn), f"{sn}.txt")
        self.assertEqual(app.format_report_filename("fw", sn), f"FW_{sn}.txt")
        self.assertEqual(app.format_report_filename("vpd", sn), f"VPD_{sn}.txt")
        self.assertEqual(app.format_report_filename("fw_raw", sn), f"FW_RAW_{sn}.md")
        self.assertEqual(app.format_report_filename("getvpd", sn), f"GETVPD_{sn}.txt")
        self.assertEqual(app.format_report_filename("ver", sn), f"VER_{sn}.txt")
        self.assertEqual(app.format_report_filename("restore_default", sn), f"Restore_Default_{sn}.txt")
        self.assertEqual(app.format_report_filename("provisioning_state", sn), f"Provisioning_State_{sn}.txt")
        with self.assertRaises(ValueError):
            app.format_report_filename("unknown_kind", sn)

    def test_resolve_output_paths_pn_sn_and_no_double_nesting(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.join(tmp, "out")
            out_dir, target_file = app.resolve_output_paths(base, "SGFVN2646836208", True, part_number="g1jny")
            self.assertEqual(out_dir, os.path.join(base, "G1JNY_SGFVN2646836208"))
            self.assertEqual(target_file, os.path.join(base, "G1JNY_SGFVN2646836208", "SGFVN2646836208.txt"))

            out_io, target_io = app.resolve_output_paths(base, "SAFVN262883610F", False, part_number="")
            self.assertEqual(out_io, os.path.join(base, "SAFVN262883610F"))
            self.assertIsNone(target_io)

            already_pn_sn = os.path.join(base, "g1jny_sgfvn2646836208")
            out_nested, target_nested = app.resolve_output_paths(
                already_pn_sn, "SGFVN2646836208", True, part_number="G1JNY"
            )
            self.assertEqual(out_nested, already_pn_sn)
            self.assertEqual(target_nested, os.path.join(already_pn_sn, "SGFVN2646836208.txt"))

    def test_compare_with_golden_sample_type_a_and_legacy_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Single-file Type-A vs legacy FW_VPD.txt + ERROR_SUMMARY.txt must not be mistaken
            gen_single = root / "gen_single"
            gen_single.mkdir()
            (gen_single / "SAFVN26468368F9.txt").write_bytes(b"line1\r\nline2")
            (gen_single / "ERROR_SUMMARY.txt").write_bytes(b"diag\r\n")

            sample_legacy_single = root / "sample_legacy_single"
            sample_legacy_single.mkdir()
            (sample_legacy_single / "FW_VPD.txt").write_bytes(b"line1\r\nline2")
            ok, diffs = app.compare_with_golden_sample(str(gen_single), str(sample_legacy_single))
            self.assertTrue(ok, msg=diffs)
            self.assertEqual(diffs[0]["matched_file"], "SAFVN26468368F9.txt")

            # 2. Dual-file Type-A vs legacy FW.txt / VPD.txt and Type-A exact match
            gen_dual = root / "gen_dual"
            gen_dual.mkdir()
            (gen_dual / "FW_SGFVN26468364CA.txt").write_bytes(b"fw-data")
            (gen_dual / "VPD_SGFVN26468364CA.txt").write_bytes(b"vpd-data")

            sample_legacy_dual = root / "sample_legacy_dual"
            sample_legacy_dual.mkdir()
            (sample_legacy_dual / "FW.txt").write_bytes(b"fw-data")
            (sample_legacy_dual / "VPD.txt").write_bytes(b"vpd-data")
            ok_dual, diffs_dual = app.compare_with_golden_sample(str(gen_dual), str(sample_legacy_dual))
            self.assertTrue(ok_dual, msg=diffs_dual)

            # Tampered VPD should fail
            (sample_legacy_dual / "VPD.txt").write_bytes(b"vpd-tampered")
            ok_tamper, _ = app.compare_with_golden_sample(str(gen_dual), str(sample_legacy_dual))
            self.assertFalse(ok_tamper)

            # 3. HPE MSA Type-A vs legacy FW.txt / FW_RAW.md
            gen_msa = root / "gen_msa"
            gen_msa.mkdir()
            (gen_msa / "FW_1VAD4ZB004.txt").write_bytes(b"msa-fw")
            (gen_msa / "FW_RAW_1VAD4ZB004.md").write_bytes(b"# raw")

            sample_legacy_msa = root / "sample_legacy_msa"
            sample_legacy_msa.mkdir()
            (sample_legacy_msa / "FW.txt").write_bytes(b"msa-fw")
            (sample_legacy_msa / "FW_RAW.md").write_bytes(b"# raw")
            ok_msa, diffs_msa = app.compare_with_golden_sample(str(gen_msa), str(sample_legacy_msa))
            self.assertTrue(ok_msa, msg=diffs_msa)

            # 4. Juno 6-file Type-A vs legacy 6-file sample
            gen_juno = root / "gen_juno"
            gen_juno.mkdir()
            juno_pairs = [
                ("FW.txt", "FW_FVBTL0000E.txt", b"fw"),
                ("VPD.txt", "VPD_FVBTL0000E.txt", b"vpd"),
                ("GETVPD.txt", "GETVPD_FVBTL0000E.txt", b"getvpd"),
                ("VER.txt", "VER_FVBTL0000E.txt", b"ver"),
                ("Restore Default.txt", "Restore_Default_FVBTL0000E.txt", b"rd"),
                ("Provisioning State.txt", "Provisioning_State_FVBTL0000E.txt", b"ps"),
            ]
            sample_legacy_juno = root / "sample_legacy_juno"
            sample_legacy_juno.mkdir()
            for old_name, new_name, payload in juno_pairs:
                (gen_juno / new_name).write_bytes(payload)
                (sample_legacy_juno / old_name).write_bytes(payload)
            ok_juno, diffs_juno = app.compare_with_golden_sample(str(gen_juno), str(sample_legacy_juno))
            self.assertTrue(ok_juno, msg=diffs_juno)

            # 5. PSU Type-A vs legacy single-file tracking filename
            gen_psu = root / "gen_psu"
            gen_psu.mkdir()
            (gen_psu / "PMV1104029G007D.txt").write_bytes(b"psu")
            sample_psu = root / "sample_psu"
            sample_psu.mkdir()
            (sample_psu / "Controller FW, Drive FW, Serial Number Tracking & Test History.txt").write_bytes(b"psu")
            ok_psu, diffs_psu = app.compare_with_golden_sample(str(gen_psu), str(sample_psu))
            self.assertTrue(ok_psu, msg=diffs_psu)


if __name__ == "__main__":
    unittest.main()
