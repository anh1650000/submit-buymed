"""Automated unit and CLI tests for Bài 2 (`checkout_v1.py`).

Run from inside ``submit/``:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from checkout_v1 import (
    ERROR_INVALID_INPUT,
    MAX_AMOUNT,
    process_order,
    process_orders,
)

SUBMIT_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = SUBMIT_DIR / "checkout_v1.py"
SAMPLE_V1_PATH = SUBMIT_DIR / "data" / "sample_v1.json"


class TestCheckoutV1BusinessRules(unittest.TestCase):
    """Tests covering discount rules, boundaries, shipping waiver, and integer arithmetic."""

    def test_discount_threshold_and_floor_rounding(self) -> None:
        # subtotal == 500,000 must NOT receive discount (> 500,000 required).
        at_threshold = process_order({"id": "D0", "subtotal": 500_000, "shipping": 30_000})
        self.assertEqual(
            at_threshold,
            {
                "id": "D0",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 30_000,
                "total": 530_000,
            },
        )

        # subtotal == 500,001 -> 8% is 40,000.08 -> floored to 40,000.
        above_threshold = process_order({"id": "D1", "subtotal": 500_001, "shipping": 30_000})
        self.assertEqual(above_threshold["automatic_discount"], 40_000)
        self.assertEqual(above_threshold["total"], 490_001)

        # subtotal == 500,012 -> 8% is 40,000.96 -> floored to 40,000 (not rounded up).
        near_next_int = process_order({"id": "D2", "subtotal": 500_012, "shipping": 30_000})
        self.assertEqual(near_next_int["automatic_discount"], 40_000)
        self.assertEqual(near_next_int["total"], 490_012)

    def test_automatic_discount_cap_90000(self) -> None:
        # 1,124,999 * 8% = 89,999.92 -> floored to 89,999 (just below cap).
        below_cap = process_order({"id": "C1", "subtotal": 1_124_999, "shipping": 30_000})
        self.assertEqual(below_cap["automatic_discount"], 89_999)
        self.assertEqual(below_cap["shipping"], 0)
        self.assertEqual(below_cap["total"], 1_035_000)

        # 1,125,000 * 8% = 90,000 exact cap.
        at_cap = process_order({"id": "C2", "subtotal": 1_125_000, "shipping": 30_000})
        self.assertEqual(at_cap["automatic_discount"], 90_000)
        self.assertEqual(at_cap["shipping"], 0)
        self.assertEqual(at_cap["total"], 1_035_000)

        # Far above cap still clamped to 90,000.
        above_cap = process_order({"id": "C3", "subtotal": 2_000_000, "shipping": 50_000})
        self.assertEqual(above_cap["automatic_discount"], 90_000)
        self.assertEqual(above_cap["shipping"], 0)
        self.assertEqual(above_cap["total"], 1_910_000)

    def test_free_shipping_boundary_uses_pre_discount_subtotal(self) -> None:
        below_free = process_order({"id": "F1", "subtotal": 1_049_999, "shipping": 30_000})
        self.assertEqual(below_free["automatic_discount"], 83_999)
        self.assertEqual(below_free["shipping"], 30_000)
        self.assertEqual(below_free["total"], 996_000)

        # Post-discount amount is 1,050,000 - 84,000 = 966,000 (< 1,050,000),
        # so shipping=0 proves free shipping is evaluated on pre-discount subtotal.
        at_free = process_order({"id": "F2", "subtotal": 1_050_000, "shipping": 30_000})
        self.assertEqual(at_free["automatic_discount"], 84_000)
        self.assertEqual(at_free["shipping"], 0)
        self.assertEqual(at_free["total"], 966_000)

    def test_discount_never_applies_to_shipping_and_voucher_is_always_zero(self) -> None:
        # Even when subtotal + shipping > 500,000, discount checks only subtotal.
        no_disc = process_order({"id": "S1", "subtotal": 490_000, "shipping": 50_000})
        self.assertEqual(no_disc["automatic_discount"], 0)
        self.assertEqual(no_disc["voucher_discount"], 0)
        self.assertEqual(no_disc["shipping"], 50_000)
        self.assertEqual(no_disc["total"], 540_000)

        # When discounted, 8% applies only to subtotal, never to shipping.
        with_disc = process_order({"id": "S2", "subtotal": 600_000, "shipping": 50_000})
        self.assertEqual(with_disc["automatic_discount"], 48_000)
        self.assertEqual(with_disc["voucher_discount"], 0)
        self.assertEqual(with_disc["shipping"], 50_000)
        self.assertEqual(with_disc["total"], 602_000)


class TestCheckoutV1ValidationAndResilience(unittest.TestCase):
    """Tests for strict input validation, id preservation, and array resilience."""

    def test_valid_endpoints_zero_and_one_billion_return_exact_ints(self) -> None:
        min_res = process_order({"id": "MIN", "subtotal": 0, "shipping": 0})
        self.assertEqual(
            min_res,
            {
                "id": "MIN",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 0,
            },
        )

        max_res = process_order({"id": "MAX", "subtotal": MAX_AMOUNT, "shipping": MAX_AMOUNT})
        self.assertEqual(
            max_res,
            {
                "id": "MAX",
                "automatic_discount": 90_000,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 999_910_000,
            },
        )

        for res in (min_res, max_res):
            for key in ("automatic_discount", "voucher_discount", "shipping", "total"):
                self.assertIs(type(res[key]), int)

    def test_out_of_range_and_invalid_types_rejected_for_subtotal_and_shipping(self) -> None:
        invalid_values = [
            -1,
            MAX_AMOUNT + 1,
            True,
            False,
            "100000",
            None,
            100.5,
            100.0,
            1e9,
        ]
        for bad_val in invalid_values:
            with self.subTest(field="subtotal", bad_val=bad_val):
                res = process_order({"id": "B_SUB", "subtotal": bad_val, "shipping": 10_000})
                self.assertEqual(res, {"id": "B_SUB", "error": ERROR_INVALID_INPUT})

            with self.subTest(field="shipping", bad_val=bad_val):
                res = process_order({"id": "B_SHP", "subtotal": 100_000, "shipping": bad_val})
                self.assertEqual(res, {"id": "B_SHP", "error": ERROR_INVALID_INPUT})

    def test_missing_required_fields_rejected(self) -> None:
        self.assertEqual(
            process_order({"id": "M1", "shipping": 10_000}),
            {"id": "M1", "error": ERROR_INVALID_INPUT},
        )
        self.assertEqual(
            process_order({"id": "M2", "subtotal": 100_000}),
            {"id": "M2", "error": ERROR_INVALID_INPUT},
        )

    def test_extra_fields_are_ignored(self) -> None:
        res = process_order(
            {
                "id": "EXT",
                "subtotal": 600_000,
                "shipping": 30_000,
                "voucher": "PROMO50",
                "note": "vip",
            }
        )
        self.assertEqual(
            res,
            {
                "id": "EXT",
                "automatic_discount": 48_000,
                "voucher_discount": 0,
                "shipping": 30_000,
                "total": 582_000,
            },
        )

    def test_id_is_not_validated_and_preserved_as_is_or_none(self) -> None:
        # Valid subtotal/shipping with unusual or missing id still computes normally.
        for raw_id in ("", 123, None):
            res = process_order({"id": raw_id, "subtotal": 100_000, "shipping": 20_000})
            self.assertEqual(res["id"], raw_id)
            self.assertEqual(res["total"], 120_000)

        missing_id_valid = process_order({"subtotal": 100_000, "shipping": 20_000})
        self.assertIsNone(missing_id_valid["id"])
        self.assertEqual(missing_id_valid["total"], 120_000)

        # Invalid subtotal/shipping also preserves id as-is or None when missing.
        self.assertEqual(
            process_order({"id": "", "subtotal": -5, "shipping": 0}),
            {"id": "", "error": ERROR_INVALID_INPUT},
        )
        self.assertEqual(
            process_order({"id": 999, "subtotal": -5, "shipping": 0}),
            {"id": 999, "error": ERROR_INVALID_INPUT},
        )
        self.assertEqual(
            process_order({"subtotal": -5, "shipping": 0}),
            {"id": None, "error": ERROR_INVALID_INPUT},
        )

    def test_non_object_elements_and_middle_error_do_not_stop_array(self) -> None:
        payload = [
            {"id": "O1", "subtotal": 600_000, "shipping": 30_000},
            123,
            "not-an-object",
            None,
            [],
            {"id": "O2", "subtotal": "bad", "shipping": 30_000},
            {"id": "O3", "subtotal": 1_050_000, "shipping": 30_000},
        ]
        results = process_orders(payload)
        self.assertEqual(
            results,
            [
                {
                    "id": "O1",
                    "automatic_discount": 48_000,
                    "voucher_discount": 0,
                    "shipping": 30_000,
                    "total": 582_000,
                },
                {"id": None, "error": ERROR_INVALID_INPUT},
                {"id": None, "error": ERROR_INVALID_INPUT},
                {"id": None, "error": ERROR_INVALID_INPUT},
                {"id": None, "error": ERROR_INVALID_INPUT},
                {"id": "O2", "error": ERROR_INVALID_INPUT},
                {
                    "id": "O3",
                    "automatic_discount": 84_000,
                    "voucher_discount": 0,
                    "shipping": 0,
                    "total": 966_000,
                },
            ],
        )


class TestCheckoutV1CLI(unittest.TestCase):
    """Subprocess CLI tests from inside ``submit/`` covering file, stdin, '-', and errors."""

    def _run_cli(
        self,
        args: list[str],
        *,
        stdin_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *args],
            cwd=str(SUBMIT_DIR),
            input=stdin_text,
            text=True,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_cli_with_sample_v1_file_and_stdin_and_dash(self) -> None:
        expected = [
            {
                "id": "S1",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 30_000,
                "total": 30_000,
            },
            {
                "id": "S2",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 30_000,
                "total": 30_001,
            },
            {
                "id": "S3",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 30_000,
                "total": 529_999,
            },
        ]

        # 1) File argument
        proc_file = self._run_cli(["data/sample_v1.json"])
        self.assertEqual(proc_file.returncode, 0, msg=proc_file.stderr)
        self.assertEqual(json.loads(proc_file.stdout), expected)

        # 2) stdin with no arguments
        sample_text = SAMPLE_V1_PATH.read_text(encoding="utf-8")
        proc_stdin = self._run_cli([], stdin_text=sample_text)
        self.assertEqual(proc_stdin.returncode, 0, msg=proc_stdin.stderr)
        self.assertEqual(json.loads(proc_stdin.stdout), expected)

        # 3) stdin with explicit '-' argument
        proc_dash = self._run_cli(["-"], stdin_text=sample_text)
        self.assertEqual(proc_dash.returncode, 0, msg=proc_dash.stderr)
        self.assertEqual(json.loads(proc_dash.stdout), expected)

    def test_cli_raw_json_floats_100_point_0_and_1e9_are_rejected(self) -> None:
        raw_json = (
            '[{"id": "FLT1", "subtotal": 100.0, "shipping": 0},'
            ' {"id": "FLT2", "subtotal": 1e9, "shipping": 0}]'
        )
        proc = self._run_cli(["-"], stdin_text=raw_json)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(
            json.loads(proc.stdout),
            [
                {"id": "FLT1", "error": ERROR_INVALID_INPUT},
                {"id": "FLT2", "error": ERROR_INVALID_INPUT},
            ],
        )

    def test_cli_errors_exit_with_code_1_and_stderr(self) -> None:
        cases = [
            (["data/does_not_exist.json"], None),
            ([], "{not valid json"),
            ([], '{"id": "OBJ_NOT_ARRAY", "subtotal": 0, "shipping": 0}'),
            (["data/sample_v1.json", "extra_arg"], None),
        ]
        for args, stdin_text in cases:
            with self.subTest(args=args, stdin_text=stdin_text):
                proc = self._run_cli(args, stdin_text=stdin_text)
                self.assertEqual(proc.returncode, 1)
                self.assertTrue(proc.stderr.strip())
                self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
