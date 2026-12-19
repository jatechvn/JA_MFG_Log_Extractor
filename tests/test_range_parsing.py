# -*- coding: utf-8 -*-
"""Unit tests for multi-format IP & SN list/range parsing."""

import unittest

from module.fleet_engine import resolve_fleet_target_ips
from module.ip_utils import expand_ip_list
from module.log_finder import parse_sn_list


class RangeParsingTests(unittest.TestCase):
    def test_expand_ip_list_formats(self):
        self.assertEqual(
            expand_ip_list("188, 189, 190", ip_prefix="172.19"),
            ["172.19.116.188", "172.19.116.189", "172.19.116.190"],
        )
        self.assertEqual(
            expand_ip_list("188 ~ 190", ip_prefix="172.19"),
            ["172.19.116.188", "172.19.116.189", "172.19.116.190"],
        )
        self.assertEqual(
            expand_ip_list(".190 ~ .188, 189, 174", ip_prefix="172.19"),
            ["172.19.116.188", "172.19.116.189", "172.19.116.190", "172.19.116.174"],
        )
        self.assertEqual(
            expand_ip_list("116.188 - 190", ip_prefix="172.19"),
            ["172.19.116.188", "172.19.116.189", "172.19.116.190"],
        )
        self.assertEqual(
            expand_ip_list("172.19.116.188..172.19.116.190\n195", ip_prefix="172.19"),
            ["172.19.116.188", "172.19.116.189", "172.19.116.190", "172.19.116.195"],
        )

    def test_expand_ip_list_errors(self):
        with self.assertRaises(ValueError):
            expand_ip_list("")
        with self.assertRaises(ValueError):
            expand_ip_list("172.19.116.10 ~ 172.19.117.12", ip_prefix="172.19")
        with self.assertRaises(ValueError):
            expand_ip_list("1 ~ 200", ip_prefix="172.19", max_hosts=128)

    def test_fleet_scan_supports_tilde_range(self):
        ips, _ = resolve_fleet_target_ips("188 ~ 190", ip_prefix="172.19")
        self.assertEqual(ips, ["172.19.116.188", "172.19.116.189", "172.19.116.190"])

    def test_parse_sn_list_multi_format(self):
        self.assertEqual(
            parse_sn_list("1VAD4YB005 ~ 008"),
            ["1VAD4YB005", "1VAD4YB006", "1VAD4YB007", "1VAD4YB008"],
        )
        self.assertEqual(
            parse_sn_list("1VAD4YB005 ~ 8"),
            ["1VAD4YB005", "1VAD4YB006", "1VAD4YB007", "1VAD4YB008"],
        )
        self.assertEqual(
            parse_sn_list("1VAD4YB008..12"),
            ["1VAD4YB008", "1VAD4YB009", "1VAD4YB010", "1VAD4YB011", "1VAD4YB012"],
        )
        self.assertEqual(
            parse_sn_list("SAFVN26468368EA ~ EF"),
            [
                "SAFVN26468368EA",
                "SAFVN26468368EB",
                "SAFVN26468368EC",
                "SAFVN26468368ED",
                "SAFVN26468368EE",
                "SAFVN26468368EF",
            ],
        )
        self.assertEqual(
            parse_sn_list("SGFVN26468364C8 ~ CC"),
            [
                "SGFVN26468364C8",
                "SGFVN26468364C9",
                "SGFVN26468364CA",
                "SGFVN26468364CB",
                "SGFVN26468364CC",
            ],
        )
        self.assertEqual(
            parse_sn_list("FTV0998648G00AG ~ AM"),
            [
                "FTV0998648G00AG",
                "FTV0998648G00AH",
                "FTV0998648G00AI",
                "FTV0998648G00AJ",
                "FTV0998648G00AK",
                "FTV0998648G00AL",
                "FTV0998648G00AM",
            ],
        )
        self.assertEqual(
            len(parse_sn_list("1VAD4YB028 ~ 02J")),
            12,
        )
        self.assertEqual(
            parse_sn_list("P61070-001, S1H41-62001\nSAFVN26468368ED - SAFVN26468368EE"),
            ["P61070-001", "S1H41-62001", "SAFVN26468368ED", "SAFVN26468368EE"],
        )

    def test_parse_sn_list_cap_enforced(self):
        with self.assertRaises(ValueError):
            parse_sn_list("1VAD4YB001 ~ 500")


if __name__ == "__main__":
    unittest.main()
