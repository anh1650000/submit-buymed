"""Automated unit, CLI, and non-regression tests for Bài 3 (`checkout_v2.py`).

Run from inside ``submit/``:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

import checkout_v1
import checkout_v2

SUBMIT_DIR = Path(__file__).resolve().parent.parent
SCRIPT_V2_PATH = SUBMIT_DIR / "checkout_v2.py"
SAMPLE_V2_PATH = SUBMIT_DIR / "data" / "sample_v2.json"

NON_REGRESSION_SEED: int = 202605
RANDOM_VALID_COUNT: int = 9_000
RANDOM_INVALID_COUNT: int = 1_000


def _to_v2_equivalent(v1_item: Any) -> Any:
    """Convert a v1 input item into its v2 equivalent with ``eligible == subtotal``."""
    if not isinstance(v1_item, dict):
        return v1_item
    if "subtotal" in v1_item:
        return {**v1_item, "eligible": v1_item["subtotal"]}
    return {**v1_item, "eligible": 0}


class TestCheckoutV2BusinessRules(unittest.TestCase):
    """Tests covering eligible-based discounts, shipping waiver, and hand-verified cases."""

    def test_hand_verified_examples(self) -> None:
        # Case 1: subtotal=800,000, eligible=600,000, shipping=30,000
        # 8% of 600,000 = 48,000; subtotal < 1,050,000 so shipping=30,000;
        # total = 800,000 - 48,000 - 0 + 30,000 = 782,000.
        case1 = checkout_v2.process_order(
            {"id": "H1", "subtotal": 800_000, "eligible": 600_000, "shipping": 30_000}
        )
        self.assertEqual(
            case1,
            {
                "id": "H1",
                "automatic_discount": 48_000,
                "voucher_discount": 0,
                "shipping": 30_000,
                "total": 782_000,
            },
        )

        # Case 2: subtotal=2,000,000, eligible=1,200,000, shipping=30,000
        # 8% of 1,200,000 = 96,000 -> capped at 90,000; subtotal >= 1,050,000 -> shipping=0;
        # total = 2,000,000 - 90,000 - 0 + 0 = 1,910,000.
        case2 = checkout_v2.process_order(
            {"id": "H2", "subtotal": 2_000_000, "eligible": 1_200_000, "shipping": 30_000}
        )
        self.assertEqual(
            case2,
            {
                "id": "H2",
                "automatic_discount": 90_000,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 1_910_000,
            },
        )

    def test_discount_threshold_and_floor_rounding_use_eligible_not_subtotal(self) -> None:
        # subtotal > 500,000, but eligible == 500,000 -> NO discount.
        at_threshold = checkout_v2.process_order(
            {"id": "E0", "subtotal": 800_000, "eligible": 500_000, "shipping": 30_000}
        )
        self.assertEqual(at_threshold["automatic_discount"], 0)
        self.assertEqual(at_threshold["total"], 830_000)

        # eligible == 500,001 -> 8% is 40,000.08 -> floored to 40,000.
        above_threshold = checkout_v2.process_order(
            {"id": "E1", "subtotal": 800_000, "eligible": 500_001, "shipping": 30_000}
        )
        self.assertEqual(above_threshold["automatic_discount"], 40_000)
        self.assertEqual(above_threshold["total"], 790_000)

        # eligible == 500,012 -> 8% is 40,000.96 -> floored to 40,000.
        floor_check = checkout_v2.process_order(
            {"id": "E2", "subtotal": 800_000, "eligible": 500_012, "shipping": 30_000}
        )
        self.assertEqual(floor_check["automatic_discount"], 40_000)
        self.assertEqual(floor_check["total"], 790_000)

    def test_cap_90000_evaluated_on_eligible(self) -> None:
        below_cap = checkout_v2.process_order(
            {"id": "EC1", "subtotal": 1_500_000, "eligible": 1_124_999, "shipping": 30_000}
        )
        self.assertEqual(below_cap["automatic_discount"], 89_999)
        self.assertEqual(below_cap["shipping"], 0)
        self.assertEqual(below_cap["total"], 1_410_001)

        at_cap = checkout_v2.process_order(
            {"id": "EC2", "subtotal": 1_500_000, "eligible": 1_125_000, "shipping": 30_000}
        )
        self.assertEqual(at_cap["automatic_discount"], 90_000)
        self.assertEqual(at_cap["shipping"], 0)
        self.assertEqual(at_cap["total"], 1_410_000)

    def test_free_shipping_depends_on_full_subtotal_not_eligible(self) -> None:
        # subtotal >= 1,050,000 with eligible=0 still gets free shipping.
        zero_eligible = checkout_v2.process_order(
            {"id": "FS1", "subtotal": 1_050_000, "eligible": 0, "shipping": 30_000}
        )
        self.assertEqual(zero_eligible["automatic_discount"], 0)
        self.assertEqual(zero_eligible["shipping"], 0)
        self.assertEqual(zero_eligible["total"], 1_050_000)

        # subtotal >= 1,050,000 with small eligible still gets free shipping.
        small_eligible = checkout_v2.process_order(
            {"id": "FS2", "subtotal": 1_050_000, "eligible": 100_000, "shipping": 30_000}
        )
        self.assertEqual(small_eligible["automatic_discount"], 0)
        self.assertEqual(small_eligible["shipping"], 0)
        self.assertEqual(small_eligible["total"], 1_050_000)

        # subtotal == 1,049,999 with eligible == subtotal does NOT get free shipping.
        not_free = checkout_v2.process_order(
            {"id": "FS3", "subtotal": 1_049_999, "eligible": 1_049_999, "shipping": 30_000}
        )
        self.assertEqual(not_free["automatic_discount"], 83_999)
        self.assertEqual(not_free["shipping"], 30_000)
        self.assertEqual(not_free["total"], 996_000)


class TestCheckoutV2ValidationAndResilience(unittest.TestCase):
    """Tests for eligible validation, inherited v1 checks, and array resilience."""

    def test_valid_eligible_boundaries_and_exact_int_types(self) -> None:
        min_res = checkout_v2.process_order(
            {"id": "V_MIN", "subtotal": 0, "eligible": 0, "shipping": 0}
        )
        self.assertEqual(
            min_res,
            {
                "id": "V_MIN",
                "automatic_discount": 0,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 0,
            },
        )

        max_res = checkout_v2.process_order(
            {
                "id": "V_MAX",
                "subtotal": checkout_v2.MAX_AMOUNT,
                "eligible": checkout_v2.MAX_AMOUNT,
                "shipping": checkout_v2.MAX_AMOUNT,
            }
        )
        self.assertEqual(
            max_res,
            {
                "id": "V_MAX",
                "automatic_discount": 90_000,
                "voucher_discount": 0,
                "shipping": 0,
                "total": 999_910_000,
            },
        )

        for res in (min_res, max_res):
            for key in ("automatic_discount", "voucher_discount", "shipping", "total"):
                self.assertIs(type(res[key]), int)

    def test_invalid_eligible_bounds_types_and_missing(self) -> None:
        # Out of [0, subtotal]
        self.assertEqual(
            checkout_v2.process_order(
                {"id": "NEG", "subtotal": 500_000, "eligible": -1, "shipping": 10_000}
            ),
            {"id": "NEG", "error": checkout_v2.ERROR_INVALID_INPUT},
        )
        self.assertEqual(
            checkout_v2.process_order(
                {"id": "OVR0", "subtotal": 0, "eligible": 1, "shipping": 10_000}
            ),
            {"id": "OVR0", "error": checkout_v2.ERROR_INVALID_INPUT},
        )
        self.assertEqual(
            checkout_v2.process_order(
                {"id": "OVR500", "subtotal": 500_000, "eligible": 500_001, "shipping": 10_000}
            ),
            {"id": "OVR500", "error": checkout_v2.ERROR_INVALID_INPUT},
        )

        # Missing eligible
        self.assertEqual(
            checkout_v2.process_order({"id": "MIS", "subtotal": 500_000, "shipping": 10_000}),
            {"id": "MIS", "error": checkout_v2.ERROR_INVALID_INPUT},
        )

        # Invalid types for eligible
        for bad_eligible in (True, False, "500000", None, 100.5, 100.0, 1e9):
            with self.subTest(bad_eligible=bad_eligible):
                res = checkout_v2.process_order(
                    {"id": "TYP", "subtotal": 600_000, "eligible": bad_eligible, "shipping": 0}
                )
                self.assertEqual(res, {"id": "TYP", "error": checkout_v2.ERROR_INVALID_INPUT})

    def test_inherited_validation_extra_fields_id_and_array_resilience(self) -> None:
        # Extra fields ignored
        ext = checkout_v2.process_order(
            {
                "id": "EXT",
                "subtotal": 800_000,
                "eligible": 600_000,
                "shipping": 30_000,
                "extra": "ignored",
            }
        )
        self.assertEqual(ext["total"], 782_000)

        # id is not validated; missing id -> None
        no_id = checkout_v2.process_order(
            {"subtotal": 800_000, "eligible": 600_000, "shipping": 30_000}
        )
        self.assertIsNone(no_id["id"])
        self.assertEqual(no_id["total"], 782_000)

        # Non-object and middle error do not abort array
        payload = [
            {"id": "A1", "subtotal": 800_000, "eligible": 600_000, "shipping": 30_000},
            42,
            {"id": "A2", "subtotal": 500_000, "eligible": 500_001, "shipping": 30_000},
            {"id": "A3", "subtotal": 2_000_000, "eligible": 1_200_000, "shipping": 30_000},
        ]
        self.assertEqual(
            checkout_v2.process_orders(payload),
            [
                {
                    "id": "A1",
                    "automatic_discount": 48_000,
                    "voucher_discount": 0,
                    "shipping": 30_000,
                    "total": 782_000,
                },
                {"id": None, "error": checkout_v2.ERROR_INVALID_INPUT},
                {"id": "A2", "error": checkout_v2.ERROR_INVALID_INPUT},
                {
                    "id": "A3",
                    "automatic_discount": 90_000,
                    "voucher_discount": 0,
                    "shipping": 0,
                    "total": 1_910_000,
                },
            ],
        )


class TestCheckoutV2NonRegressionAgainstV1(unittest.TestCase):
    """Non-regression suite proving v2(eligible=subtotal) == v1 on 10,060 samples."""

    def test_v2_matches_v1_on_boundaries_and_10000_seeded_random_samples(self) -> None:
        rng = random.Random(NON_REGRESSION_SEED)
        samples_v1: list[Any] = []

        # 1) All v1 boundary points (valid combinations: 12 * 3 = 36)
        boundary_subtotals = [
            0,
            1,
            499_999,
            500_000,
            500_001,
            500_012,
            1_049_999,
            1_050_000,
            1_124_999,
            1_125_000,
            2_000_000,
            checkout_v1.MAX_AMOUNT,
        ]
        boundary_shippings = [0, 30_000, checkout_v1.MAX_AMOUNT]
        idx = 0
        for sub in boundary_subtotals:
            for shp in boundary_shippings:
                samples_v1.append({"id": f"BV_{idx}", "subtotal": sub, "shipping": shp})
                idx += 1

        # 2) All v1 boundary/type invalid samples (24 samples)
        invalid_tokens: list[Any] = [-1, checkout_v1.MAX_AMOUNT + 1, True, False, "100", None, 100.5, 100.0, 1e9]
        for j, bad in enumerate(invalid_tokens):
            samples_v1.append({"id": f"BI_SUB_{j}", "subtotal": bad, "shipping": 30_000})
            samples_v1.append({"id": f"BI_SHP_{j}", "subtotal": 600_000, "shipping": bad})
        samples_v1.append({"id": "BI_MISS_SUB", "shipping": 30_000})
        samples_v1.append({"id": "BI_MISS_SHP", "subtotal": 600_000})
        samples_v1.extend([123, "non-object", None, []])

        # 3) 9,000 seeded random valid samples (full range + dense boundary neighborhoods)
        id_variants: list[Any] = ["", 0, None]
        for k in range(RANDOM_VALID_COUNT):
            band = k % 5
            if band == 0:
                sub = rng.randint(499_900, 500_200)
            elif band == 1:
                sub = rng.randint(1_049_900, 1_050_200)
            elif band == 2:
                sub = rng.randint(1_124_900, 1_125_200)
            elif band == 3:
                sub = rng.randint(0, 1_000)
            else:
                sub = rng.randint(0, checkout_v1.MAX_AMOUNT)
            shp = rng.randint(0, checkout_v1.MAX_AMOUNT) if k % 4 == 0 else rng.randint(0, 100_000)

            if k % 100 == 0:
                item_id = id_variants[(k // 100) % len(id_variants)]
                samples_v1.append({"id": item_id, "subtotal": sub, "shipping": shp})
            elif k % 100 == 50:
                samples_v1.append({"subtotal": sub, "shipping": shp})
            else:
                samples_v1.append({"id": f"RV_{k}", "subtotal": sub, "shipping": shp})

        # 4) 1,000 seeded random invalid samples
        bad_pool: list[Any] = [
            -1,
            -999_999,
            checkout_v1.MAX_AMOUNT + 1,
            checkout_v1.MAX_AMOUNT + 50_000,
            True,
            False,
            "500000",
            "",
            None,
            123.45,
            100.0,
            1e9,
        ]
        for k in range(RANDOM_INVALID_COUNT):
            kind = k % 5
            if kind == 0:
                samples_v1.append(
                    {"id": f"RI_{k}", "subtotal": rng.choice(bad_pool), "shipping": rng.randint(0, 50_000)}
                )
            elif kind == 1:
                samples_v1.append(
                    {"id": f"RI_{k}", "subtotal": rng.randint(0, 2_000_000), "shipping": rng.choice(bad_pool)}
                )
            elif kind == 2:
                samples_v1.append({"id": f"RI_{k}", "shipping": rng.randint(0, 50_000)})
            elif kind == 3:
                samples_v1.append({"id": f"RI_{k}", "subtotal": rng.randint(0, 2_000_000)})
            else:
                samples_v1.append(rng.choice([123, "bad", None, [1, 2]]))

        self.assertEqual(len(samples_v1), 10_060)

        samples_v2 = [_to_v2_equivalent(item) for item in samples_v1]
        results_v1 = checkout_v1.process_orders(samples_v1)
        results_v2 = checkout_v2.process_orders(samples_v2)

        self.assertEqual(len(results_v1), len(results_v2))
        valid_checked = 0
        invalid_checked = 0
        for idx, (r1, r2) in enumerate(zip(results_v1, results_v2, strict=True)):
            self.assertEqual(r2, r1, msg=f"Mismatch at sample index {idx}: v1={r1}, v2={r2}")
            for key in r1:
                self.assertIs(type(r2[key]), type(r1[key]), msg=f"Type mismatch at {idx} key={key}")
            if "error" in r1:
                invalid_checked += 1
            else:
                valid_checked += 1

        self.assertEqual(valid_checked, 9_036)
        self.assertEqual(invalid_checked, 1_024)
        self.assertEqual(valid_checked + invalid_checked, 10_060)


class TestCheckoutV2CLI(unittest.TestCase):
    """Subprocess CLI tests from inside ``submit/`` covering sample_v2, stdin, '-', and errors."""

    def _run_cli(
        self,
        args: list[str],
        *,
        stdin_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_V2_PATH), *args],
            cwd=str(SUBMIT_DIR),
            input=stdin_text,
            text=True,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    def test_cli_with_sample_v2_file_stdin_and_dash(self) -> None:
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

        proc_file = self._run_cli(["data/sample_v2.json"])
        self.assertEqual(proc_file.returncode, 0, msg=proc_file.stderr)
        self.assertEqual(json.loads(proc_file.stdout), expected)

        sample_text = SAMPLE_V2_PATH.read_text(encoding="utf-8")
        proc_stdin = self._run_cli([], stdin_text=sample_text)
        self.assertEqual(proc_stdin.returncode, 0, msg=proc_stdin.stderr)
        self.assertEqual(json.loads(proc_stdin.stdout), expected)

        proc_dash = self._run_cli(["-"], stdin_text=sample_text)
        self.assertEqual(proc_dash.returncode, 0, msg=proc_dash.stderr)
        self.assertEqual(json.loads(proc_dash.stdout), expected)

    def test_cli_raw_json_floats_in_eligible_rejected(self) -> None:
        raw_json = (
            '[{"id": "E_FLT1", "subtotal": 600000, "eligible": 500000.0, "shipping": 0},'
            ' {"id": "E_FLT2", "subtotal": 1000000000, "eligible": 1e9, "shipping": 0}]'
        )
        proc = self._run_cli(["-"], stdin_text=raw_json)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(
            json.loads(proc.stdout),
            [
                {"id": "E_FLT1", "error": checkout_v2.ERROR_INVALID_INPUT},
                {"id": "E_FLT2", "error": checkout_v2.ERROR_INVALID_INPUT},
            ],
        )

    def test_cli_errors_exit_with_code_1_and_stderr(self) -> None:
        cases = [
            (["data/does_not_exist.json"], None),
            ([], "{bad json"),
            ([], '{"id": "NOT_ARRAY", "subtotal": 0, "eligible": 0, "shipping": 0}'),
            (["data/sample_v2.json", "extra_arg"], None),
        ]
        for args, stdin_text in cases:
            with self.subTest(args=args, stdin_text=stdin_text):
                proc = self._run_cli(args, stdin_text=stdin_text)
                self.assertEqual(proc.returncode, 1)
                self.assertTrue(proc.stderr.strip())
                self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
